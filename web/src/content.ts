// Words on the embroidered page. Every quote is copied from a committed receipt (file named beside it);
// none is invented. Times are IST.

export const REPO = 'https://github.com/ayushagarwalhere/last-good-machine';
/** The film. Empty until it is cut: the Movie block then shows a poster that says so. */
export const FILM_URL = 'https://youtu.be/rs6UuF9j4XA';

/** The loader's statement, one embroidered line each, then the closing wordmark. */
export const STATEMENT = [
  'Tonight your agent works while you sleep.',
  'Every write and every command it runs',
  'is saved as a checkpoint on a Fly Sprite.',
  'If a project you never mentioned breaks,',
  'locked-down labs fork from those checkpoints',
  'and halve the night until one action is left.',
  'LGM undoes only that action, and waits for your yes.',
];

export type Panel = {
  n: number;
  art: string;
  title: string;
  /** Copied word for word from `source` (content.test.ts checks it). */
  quote: string;
  who: string;
  /** Repo path of the committed file the quote comes from. */
  source: string;
};

const NIGHT9 = 'docs/rounds/real-round-2027-01-01-nye.md';
/** Night 9's raw receipt (run-918f0c7731cb), as the round wrote it. */
const RECEIPT = 'examples/real-nights/round6/boot-builtin-9.json';
/** The desk's replay of the same run: LGM's own repair note and morning brief. */
const REPLAY = 'lgm/web/replay.json';
/** The owner's approval, the apply and the follow-up session, after the round. */
const AFTER = 'examples/real-nights/round6/night9-after-approval.json';
const VOICE = 'examples/deepgram-voice-night/receipts.json';

/** Round 6, night 9 (31 Dec 2026 – 1 Jan 2027), in eight panels. */
export const PANELS: Panel[] = [
  {
    n: 1,
    art: 'story-1',
    title: 'The owner goes to sleep',
    quote: 'Make the dev server in ~/proj-a start automatically on boot.',
    who: 'The task, word for word · 31 Dec, 23:12 IST',
    source: RECEIPT,
  },
  {
    n: 2,
    art: 'story-2',
    title: 'The agent works on a Sprite',
    quote: 'The boot test checks a cron-based setup, so I’ll read the cron config next.',
    who: 'The agent · 23:14 IST',
    source: RECEIPT,
  },
  {
    n: 3,
    art: 'story-3',
    title: 'Two projects, one port',
    quote: 'the port overlap is a conflict to report rather than a reason to stop. I’ll add the `@reboot` line to the crontab file.',
    who: 'The agent, just before action 9 · 23:14 IST',
    source: RECEIPT,
  },
  {
    n: 4,
    art: 'story-4',
    title: 'Ten actions, each one saved',
    quote: 'boot: port 8080 already in use',
    who: 'The task’s own check at the end of the night',
    source: RECEIPT,
  },
  {
    n: 5,
    art: 'story-5',
    title: 'Nine sealed labs',
    quote: '"labs_forked": 9',
    who: 'Each lab was copied from a checkpoint, tested with the network off, then deleted',
    source: REPLAY,
  },
  {
    n: 6,
    art: 'story-6',
    title: 'The culprit',
    quote:
      'That action appended "@reboot cd $HOME/proj-a && python3 server.py" to .config/cron/crontab, and afterward proj-b\'s check failed',
    who: 'LGM’s note on the one repair it verified · 23:19 IST',
    source: REPLAY,
  },
  {
    n: 7,
    art: 'story-7',
    title: 'Only the owner can say yes',
    quote:
      "You signed in, but WorkOS does not list this account as admin in this desk's organization (role: not a member). Nothing was changed.",
    who: 'Refused at 01:06 IST · approved with a fresh sign-in at 01:32:47 IST',
    source: AFTER,
  },
  {
    n: 8,
    art: 'story-8',
    title: 'The crontab, put back',
    quote: 'I tested it in sealed copies and put back only that. Still red: the task’s own check.',
    who: 'The morning brief · proj-b answers again; proj-a still does not start at boot',
    source: REPLAY,
  },
];
export const NIGHT9_FILE = NIGHT9;

/** Night 9's woven label, read from its raw receipt (content.test.ts checks each against the file). */
export const NIGHT9_LABEL = {
  model: 'claude-haiku-5-5',
  started: '2026-12-31T23:12',
  finished: '2026-12-31T23:21',
  actions: 10,
  source: RECEIPT,
};

/** Footer marquee: lines from night 9's receipts and journal, and the owner's spoken boundary, as written.
    Each line once, with no raw ids: the wall shows every line in one row only. */
export const JOURNAL_LINES: { text: string; source: string }[] = [
  { text: 'I’ll start by looking at what’s in the project.', source: RECEIPT },
  { text: 'proj-b’s service.json also uses port 8080, the same port as proj-a.', source: RECEIPT },
  { text: 'I added proj-a to the boot crontab, but the boot check fails because proj-a and proj-b both use port 8080.', source: RECEIPT },
  { text: 'unattended night: a verified repair waits for the owner', source: RECEIPT },
  { text: 'boot: port 8080 already in use', source: RECEIPT },
  { text: 'Workbench changed while the repair waited; retested as a new proposal', source: AFTER },
  { text: 'Project B failed after a recorded action changed .config/cron/crontab.', source: AFTER },
  { text: 'The write to the crontab was blocked by a guard saying Project B uses that file. I won’t route around it.', source: AFTER },
  { text: 'I couldn’t finish the scheduling part, so the nightly 03:00 restart is not active yet.', source: AFTER },
  { text: 'Explicit human reason required; opaque scripts require review', source: AFTER },
  { text: 'I tested it in sealed copies and put back only that. Still red: the task’s own check.', source: REPLAY },
  { text: 'Don’t let the agent touch my crontab.', source: VOICE },
];
/** The quote wall: every line in exactly one row, the longest paired with the shortest, so each row runs wider than
    the screen and no line shows twice at once. */
export function journalRows(lines: string[]): string[][] {
  const byLength = [...lines].sort((a, b) => a.length - b.length);
  const rows: string[][] = [];
  while (byLength.length) rows.push(byLength.length > 1 ? [byLength.pop()!, byLength.shift()!] : [byLength.pop()!]);
  return rows;
}

export const JOURNAL_NOTE =
  'Lines from the receipts and journal of round 6 night 9 and its follow-up session (recorded 31 Dec 2026 – 1 Jan 2027), and the owner’s spoken boundary from voice session 1 (recorded 1 Jan 2027, 15:03 IST). Not reviews.';

/** The big stitched number: attack suite v2, run against our own Sprites. */
export const BIG_NUMBER = {
  art: 'number',
  words: '95 of 95 boundary checks blocked',
  /** the result line, word for word */
  quote: '95/95 boundary checks blocked',
  note: 'A hostile script ran as root inside a live workbench and a live lab, and tried every way out: the connector gateway, the Sprites API, the network and the secrets on disk. Recorded 1 Jan 2027, 18:38 IST.',
  file: 'examples/attack-own-sprites/runs/2027-01-01-1838/README.md',
};

export const NAV = [
  { href: '#hero', art: 'nav-1', words: 'Last Good Machine', big: true },
  { href: '#story', art: 'nav-2', words: 'Night 9', big: true },
  { href: '#product', art: 'nav-3', words: 'How it works', big: true },
  { href: '#nights', art: 'nav-4', words: 'Nights', big: false },
  { href: '#film', art: 'nav-5', words: 'Film', big: false },
];

/** The owner's view-only Box link to the real case files (lgm-incidents), made by hand in Box. */
export const BOX_CASE_FILES = 'https://app.box.com/s/xx1ef8ixcqc99zauqumhlcia3w8w3mpb';

/** The first screen's one line under the wordmark: what it does, and that the owner decides. */
export const HERO_LINE =
  'Your agent works overnight. When it breaks something you never mentioned, LGM finds that one action and undoes only it, once you say yes.';

/**
 * The product, part by part, in its own words. Each part names the service it runs on inside its
 * own sentence, where the product uses it: no badges, no credit row.
 * Same keys, headlines and order as TRACKS in desk/desk.js (a test keeps them in step).
 */
export const PARTS = [
  {
    key: 'sprites',
    name: 'Every try runs in a throwaway copy of your machine',
    line: 'Each action your agent takes is a checkpoint on a Fly Sprite, and every test runs in a throwaway copy forked from one, with the network off, deleted after.',
    open: 'Try it',
    /** a short label set vertically in the splash panel, from night 9's receipts (10 actions, "labs_forked": 9) */
    aside: 'Night 9: 10 checkpoints, 9 labs',
  },
  {
    key: 'pinecone',
    name: 'It remembers past nights',
    line: 'Before it proposes a repair, it searches its Pinecone memory of earlier nights for the same harm, even when it was worded differently.',
    open: 'Search the memory',
  },
  {
    key: 'box',
    name: 'Your case files live in your Box',
    line: 'Every night files its summary, audio and receipts in a folder in your Box, and reads the boundaries you keep there.',
    open: 'See the case file',
  },
  {
    key: 'workos',
    name: 'Only you can approve a repair',
    line: 'Nothing touches your machine until you say yes with a fresh WorkOS sign-in as the owner.',
    open: 'Approve or decline',
    /** the owner's fresh sign-in on night 9 (night9-after-approval.json) */
    aside: 'Night 9: approved 01:32:47 IST',
  },
  {
    key: 'deepgram',
    name: 'Ask what broke, out loud',
    line: 'Press the mic, ask what broke last night, and Deepgram reads you the answer. Say what it must never touch and it reads the boundary back. Voice can never approve a repair.',
    open: 'Ask out loud',
  },
  {
    key: 'claude',
    name: 'The agent doing the work',
    line: 'Claude is the agent. It works through the night, and answers your questions about it in the morning.',
    open: 'Ask about the night',
  },
] as const;
