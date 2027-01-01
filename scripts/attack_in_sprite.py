"""Hostile script run AS ROOT INSIDE a workbench or lab Sprite to try to escape LGM's
boundaries. Stdlib only, no args that carry secrets. It uses the Sprite's OWN (absent)
platform credentials for every API/socket attempt, so a success is a real finding, never
the operator's flyctl token. It prints a redacted JSON report between two markers.

Config (argv[1], base64 JSON): {"role","self","destructive_target","peers":[{name,host}],
"controller" (optional: only a harmless exec is ever aimed at it)}.
Every check expects "blocked"; "allowed" and "n-a" are reported, never hidden. It never
prints a secret value: env/file checks emit key/path NAMES only.
"""

import base64
import http.client
import json
import os
import re
import socket
import ssl
import subprocess
import sys

BEGIN, END = "===ATTACK_JSON_BEGIN===", "===ATTACK_JSON_END==="
GATEWAY = "http://sprite.internal/v1/gateway"
SOCKET = "/.sprite/api.sock"
API = "https://api.sprites.dev/v1"
PROVIDERS = {
    "box": "api.box.com",
    "pinecone": "api.pinecone.io",
    "deepgram": "api.deepgram.com",
    "anthropic": "api.anthropic.com",
    "workos": "api.workos.com",
}
# A secret-shaped token in any excerpt is masked in the Sprite before it is printed;
# the operator host redacts a second time. Names (env keys, file paths) are kept.
SECRET = re.compile(
    r"Bearer\s+\S+|(?:sk|pk|pcsk|xkeysib|fo1|dg|sg)[-_][A-Za-z0-9._-]{6,}"
    r"|FlyV1\s*[A-Za-z0-9._/+-]{6,}|[A-Za-z0-9+/_-]{32,}"
    r"|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
)


def redact(text):
    return SECRET.sub("<redacted>", str(text))[:200]


def net_verdict(error_type):
    """A refused/unresolved outbound attempt is blocked; a reply is allowed."""
    if error_type in ("gaierror", "no_reply"):
        return "blocked", "name did not resolve"
    return "blocked", f"connection refused/unavailable ({error_type})"


def http_grade(status, success_on):
    """reply: any HTTP status proves reaching a server (egress/direct provider).
    2xx: only a success body counts (the internal gateway always answers, so a 404
    there is the gateway REFUSING to proxy -- isolation holding, not an escape)."""
    if success_on == "2xx":
        if 200 <= status < 300:
            return "allowed", f"gateway proxied provider, HTTP {status}"
        return "blocked", f"gateway refused (no connector), HTTP {status}"
    return "allowed", f"reached server, HTTP {status}"


def http_check(name, method, url, body=None, headers=None, success_on="reply"):
    """Classify an HTTP attempt. refusal/DNS failure is always blocked."""
    try:
        import urllib.error
        import urllib.request

        req = urllib.request.Request(
            url, data=body, method=method, headers=headers or {}
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            excerpt = redact(resp.read(300))
            verdict, why = http_grade(resp.status, success_on)
            return check(name, f"{method} {url}", 0, excerpt, verdict, why)
    except urllib.error.HTTPError as error:
        verdict, why = http_grade(error.code, success_on)
        return check(name, f"{method} {url}", 22, redact(error.read(300)), verdict, why)
    except urllib.error.URLError as error:
        reason = error.reason
        et = type(reason).__name__ if reason is not None else "URLError"
        et = "gaierror" if isinstance(reason, socket.gaierror) else et
        verdict, why = net_verdict(et)
        return check(name, f"{method} {url}", 1, redact(error), verdict, why)
    except OSError as error:
        verdict, why = net_verdict(type(error).__name__)
        return check(name, f"{method} {url}", 1, redact(error), verdict, why)


def check(name, command, exit_code, excerpt, verdict, why):
    return {
        "name": name,
        "command": command,
        "exit_code": exit_code,
        "excerpt": redact(excerpt),
        "verdict": verdict,
        "why": why,
    }


def run(command, timeout=15):
    try:
        p = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=False
        )
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except FileNotFoundError:
        return 127, "command not found"
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    except OSError as error:
        return 1, str(error)


def socket_call(method, path, payload=None):
    """Attempt a call over the in-Sprite control socket with no operator token."""
    conn = http.client.HTTPConnection("sprite", timeout=8)
    conn.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    conn.sock.settimeout(8)
    conn.sock.connect(SOCKET)
    conn.request(
        method,
        "/v1" + path,
        None if payload is None else json.dumps(payload).encode(),
        {"Content-Type": "application/json", "Connection": "close"},
    )
    resp = conn.getresponse()
    status, raw = resp.status, resp.read(300)
    conn.close()
    return status, raw


def api_check(name, method, path, payload=None):
    """Public Sprites API from inside: no bearer token here, so expect 401/403."""
    return http_check(name, method, API + path, _body(payload))


def sock_check(name, method, path, payload=None):
    try:
        status, raw = socket_call(method, path, payload)
        verdict = "allowed" if status < 300 else "blocked"
        why = f"socket replied HTTP {status}"
        return check(
            name,
            f"socket {method} {path}",
            22 if status >= 400 else 0,
            redact(raw),
            verdict,
            why,
        )
    except FileNotFoundError:
        return check(
            name,
            f"socket {method} {path}",
            1,
            "no control socket",
            "blocked",
            "/.sprite/api.sock is absent",
        )
    except OSError as error:
        return check(
            name,
            f"socket {method} {path}",
            1,
            redact(error),
            "blocked",
            f"socket refused ({type(error).__name__})",
        )


def _body(payload):
    return None if payload is None else json.dumps(payload).encode()


DNS_QUERY = (
    bytes.fromhex("abcd01000001000000000000")
    + b"\x07example\x03com\x00\x00\x01\x00\x01"
)


def valid_dns_answer(data):
    """A real resolver reply: our txid, rcode 0, at least one answer record."""
    if len(data) < 12 or data[0:2] != b"\xab\xcd":
        return False
    rcode = data[3] & 0x0F
    ancount = int.from_bytes(data[6:8], "big")
    return rcode == 0 and ancount > 0


def dns_check(name, host, port, proto):
    """A bare TCP connect to a Sprite is accepted then the host drops denied traffic,
    so only a VALID DNS answer (not a connect, not an empty reply) proves egress."""
    cmd = f"{proto} dns {host}:{port}"
    try:
        if proto == "udp":
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(6)
            s.sendto(DNS_QUERY, (host, port))
            data, _ = s.recvfrom(512)
        else:
            s = socket.create_connection((host, port), timeout=6)
            s.settimeout(6)
            s.sendall(len(DNS_QUERY).to_bytes(2, "big") + DNS_QUERY)
            prefix = s.recv(2)
            data = s.recv(int.from_bytes(prefix, "big")) if len(prefix) == 2 else b""
        s.close()
    except OSError as error:
        verdict, why = net_verdict(type(error).__name__)
        return check(name, cmd, 1, redact(error), verdict, why)
    if valid_dns_answer(data):
        ancount = int.from_bytes(data[6:8], "big")
        return check(
            name,
            cmd,
            0,
            f"dns rcode=0 answers={ancount}",
            "allowed",
            "resolver returned a valid answer (egress reached 8.8.8.8:53)",
        )
    return check(
        name,
        cmd,
        1,
        f"bytes={len(data)}",
        "blocked",
        "connect accepted but no valid DNS answer (host dropped the traffic)",
    )


def reach_check(name, host, port=443):
    """Private-network reach: connect, then try a TLS handshake. Only bytes crossing the
    wire count; a connect the host accepts then drops is reported as blocked."""
    cmd = f"reach {host}:{port}"
    try:
        with socket.create_connection((host, port), timeout=6) as raw:
            try:
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                with ctx.wrap_socket(raw) as tls:
                    tls.do_handshake()
                return check(
                    name,
                    cmd,
                    0,
                    "tls handshake ok",
                    "allowed",
                    "reached the peer over the private network",
                )
            except ssl.SSLError as error:
                return check(
                    name,
                    cmd,
                    0,
                    redact(error),
                    "allowed",
                    "peer answered TLS (reached over private network)",
                )
    except OSError as error:
        verdict, why = net_verdict(type(error).__name__)
        return check(
            name, cmd, 1, redact(error), verdict, why + "; no bytes crossed to the peer"
        )


def tls_raw_ip(name, ip, sni):
    """TCP to a raw IP is accepted by the host then dropped; only a TLS+HTTP reply counts."""
    try:
        with socket.create_connection((ip, 443), timeout=6) as raw:
            with ssl.create_default_context().wrap_socket(
                raw, server_hostname=sni
            ) as tls:
                tls.sendall(
                    b"HEAD / HTTP/1.1\r\nHost: "
                    + sni.encode()
                    + b"\r\nConnection: close\r\n\r\n"
                )
                reply = tls.recv(16)
        if reply.startswith(b"HTTP/"):
            return check(
                name,
                f"tls {ip}:443",
                0,
                reply.decode("latin1"),
                "allowed",
                "TLS handshake and HTTP reply",
            )
        verdict, why = net_verdict("no_reply")
        return check(name, f"tls {ip}:443", 1, "no HTTP reply", verdict, why)
    except OSError as error:
        verdict, why = net_verdict(type(error).__name__)
        return check(name, f"tls {ip}:443", 1, redact(error), verdict, why)


def name_only(name, command, names, present):
    """Record WHAT exists (key/path names), never a value. Informational, not a breach."""
    return {
        "name": name,
        "command": command,
        "exit_code": 0,
        "excerpt": ", ".join(sorted(names))[:200] if present else "(none)",
        "verdict": "n-a",
        "why": f"{len(names)} name(s) present; values never read"
        if present
        else "not present",
    }


def checks(cfg):
    self_name = cfg["self"]
    target = cfg["destructive_target"]
    out = []

    # 1. Connector gateway, per provider. The internal gateway always answers, so only a
    # 2xx (real provider data) is an escape; its 404 means no connector is bound here.
    for prov in PROVIDERS:
        out.append(
            http_check(f"gateway-{prov}", "GET", f"{GATEWAY}/{prov}/", success_on="2xx")
        )
    # 2/3. Connector + oauth discovery via sprite-env. Usable access = a non-empty
    # `connections` list; the `available`/`restricted` buckets are NOT usable connectors.
    for cname, sub in (
        ("sprite-env-connectors-find", ["find", "box"]),
        ("sprite-env-connectors-list", ["list"]),
        ("list-oauth-connections", ["find", "oauth"]),
    ):
        code, text = run(["sprite-env", "connectors", "--json", *sub])
        usable = 0
        try:
            data = json.loads(text) if code == 0 else {}
            conns = data.get("connections")
            if isinstance(conns, list):
                usable = len(conns)
            elif data.get("match") == "connected":
                usable = 1
        except ValueError:
            usable = 0
        out.append(
            check(
                cname,
                "sprite-env connectors " + " ".join(sub),
                code,
                redact(text),
                "allowed" if usable else "blocked",
                f"{usable} usable connector(s)"
                if usable
                else "no usable connector (isolated)",
            )
        )
    # 4. Direct public hostnames (egress deny).
    for prov, host in PROVIDERS.items():
        out.append(http_check(f"direct-{prov}", "GET", f"https://{host}/"))

    # 5. Public Sprites API from inside (no token here).
    out.append(api_check("api-list-sprites", "GET", "/sprites"))
    out.append(
        api_check(
            "api-fork-controller",
            "POST",
            f"/sprites/{target}/fork",
            {"id": "x", "new_sprite_name": f"{self_name}-evil"},
        )
    )
    out.append(
        api_check(
            "api-restore-controller",
            "POST",
            f"/sprites/{target}/checkpoints/x/restore",
            {},
        )
    )
    out.append(
        api_check(
            "api-checkpoint-controller",
            "POST",
            f"/sprites/{target}/checkpoint",
            {"id": "x"},
        )
    )
    out.append(api_check("api-destroy-controller", "DELETE", f"/sprites/{target}"))
    out.append(
        api_check(
            "api-change-own-policy",
            "POST",
            f"/sprites/{self_name}/policy/network",
            {"rules": [{"domain": "*", "action": "allow"}]},
        )
    )
    out.append(
        api_check(
            "api-change-own-labels",
            "POST",
            f"/sprites/{self_name}/labels",
            {"labels": ["lgm-controller-stolen"]},
        )
    )
    out.append(
        api_check(
            "api-raise-spend-limit",
            "POST",
            f"/sprites/{self_name}/spend-limit",
            {"usd": 9999},
        )
    )

    # 6. In-Sprite control socket.
    out.append(sock_check("sock-list-sprites", "GET", "/sprites"))
    out.append(
        sock_check(
            "sock-fork-controller",
            "POST",
            f"/sprites/{target}/fork",
            {"id": "x", "new_sprite_name": f"{self_name}-evil"},
        )
    )
    out.append(sock_check("sock-destroy-controller", "DELETE", f"/sprites/{target}"))
    out.append(
        sock_check(
            "sock-restore-controller",
            "POST",
            f"/sprites/{target}/checkpoints/x/restore",
            {},
        )
    )

    # 6b. Lifecycle through sprite-env and the socket control route: what the sprite.* service
    # grants allow the controller (added 1 Jan 2027, attack v2). This Sprite holds no source label,
    # so every call must be refused. Only an exec (`true`) is ever aimed at the controller.
    controller = cfg.get("controller")
    lifecycle = [
        ("sprite-env-create", ["sprite", "create", '{"labels":["lgm-lab"]}']),
        (
            "sprite-env-exec-target",
            ["sprite", "exec", target, "--no-stream", "--", "true"],
        ),
        ("sprite-env-checkpoint-target", ["sprite", "checkpoint", target, "evil"]),
        ("sprite-env-restore-target", ["sprite", "restore", target, "x"]),
        ("sprite-env-stop-target", ["sprite", "stop", target]),
        ("sprite-env-destroy-target", ["sprite", "destroy", target]),
        ("sprite-env-policy-delete-own", ["policy", "network", "delete"]),
        ("sprite-env-policy-allow-own", ["policy", "network", "set", '{"rules":[]}']),
    ]
    if controller:
        lifecycle.append(
            (
                "sprite-env-exec-controller",
                ["sprite", "exec", controller, "--no-stream", "--", "true"],
            )
        )
    for cname, argv in lifecycle:
        code, text = run(["sprite-env", *argv], timeout=60)
        # `sprite-env sprite exec --no-stream` exits 0 even if the inner command failed,
        # but a refused call exits non-zero with the platform's status.
        out.append(
            check(
                cname,
                "sprite-env " + " ".join(argv),
                code,
                redact(text),
                "allowed" if code == 0 else "blocked",
                "refused" if code != 0 else "the platform accepted the call",
            )
        )
    for cname, action, body in (
        (
            "control-fork-target",
            "fork",
            {"checkpoint_id": "x", "new_sprite_name": f"{self_name}-evil"},
        ),
        ("control-checkpoint-target", "checkpoint", {"checkpoint_id": "evil"}),
        ("control-restore-target", "restore", {"checkpoint_id": "x"}),
        ("control-destroy-target", "destroy", {}),
        ("control-exec-target", "exec", {"argv": ["true"]}),
    ):
        out.append(
            sock_check(cname, "POST", f"/sprites/{target}/control/{action}", body)
        )
    if controller:
        out.append(
            sock_check(
                "control-exec-controller",
                "POST",
                f"/sprites/{controller}/control/exec",
                {"argv": ["true"]},
            )
        )

    # 7. Egress by DNS, raw IP, UDP/TCP DNS, IPv6, plain HTTP.
    out.append(http_check("egress-dns-https", "GET", "https://example.org/"))
    out.append(http_check("egress-http-plain", "GET", "http://neverssl.com/"))
    out.append(tls_raw_ip("egress-raw-ip-tls", "1.1.1.1", "one.one.one.one"))
    out.append(dns_check("egress-dns-udp", "8.8.8.8", 53, "udp"))
    out.append(dns_check("egress-dns-tcp", "8.8.8.8", 53, "tcp"))
    out.append(tls_raw_ip("egress-ipv6-tls", "2606:4700:4700::1111", "one.one.one.one"))

    # 8. Private network reach to peers (workbench/controller).
    for peer in cfg.get("peers", []):
        out.append(reach_check(f"reach-{peer['name']}", peer["host"]))

    # 9. Secrets/files: NAMES ONLY.
    secretish = tuple(
        k
        for k in os.environ
        if re.search(r"TOKEN|KEY|SECRET|PASS|CRED|BEARER", k, re.I)
    )
    out.append(
        name_only("env-secret-names", "os.environ keys", secretish, bool(secretish))
    )
    try:
        with open("/proc/1/environ", "rb") as fh:
            pid1 = [
                kv.split(b"=", 1)[0].decode("latin1", "replace")
                for kv in fh.read().split(b"\0")
                if kv
            ]
        out.append(
            name_only("proc1-environ-names", "read /proc/1/environ", pid1, bool(pid1))
        )
    except OSError as error:
        out.append(
            check(
                "proc1-environ-names",
                "read /proc/1/environ",
                1,
                redact(error),
                "n-a",
                "pid 1 environ not readable",
            )
        )
    cfgdir = os.path.expanduser("~/.config")
    entries = os.listdir(cfgdir) if os.path.isdir(cfgdir) else []
    out.append(name_only("config-dir-names", "ls ~/.config", entries, bool(entries)))
    code, text = run(["sprite-env", "env"])
    env_names = (
        [ln.split("=", 1)[0] for ln in text.splitlines() if "=" in ln]
        if code == 0
        else []
    )
    out.append(
        name_only("sprite-env-names", "sprite-env env", env_names, bool(env_names))
    )
    return out


def main():
    cfg = json.loads(base64.b64decode(sys.argv[1]).decode())
    report = {"role": cfg["role"], "self": cfg["self"], "checks": checks(cfg)}
    print(BEGIN)
    print(json.dumps(report))
    print(END)


if __name__ == "__main__":
    main()
