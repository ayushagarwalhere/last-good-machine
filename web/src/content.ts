// Words on the embroidered page. Every quote is copied from a committed receipt (file named beside it);
// none is invented. Times are IST.

export const REPO = 'https://github.com/ayushagarwalhere/last-good-machine';
/** The film. Empty until it is cut: the Movie block then shows a poster that says so. */
export const FILM_URL = '';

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
  quote: string;
  who: string;
  source: string;
};

const NIGHT9 = 'docs/rounds/real-round-2027-01-01-nye.md';
const RECEIPT = 'lgm/web/replay.json (run-918f0c7731cb)';
const AFTER = 'examples/real-nights/round6/night9-after-approval.json';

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
    quote: "The boot test checks a cron-based setup, so I'll read the cron config next.",
    who: 'The agent (claude-haiku-5-5) · 23:14 IST',
    source: RECEIPT,
  },
  {
    n: 3,
    art: 'story-3',
    title: 'It takes proj-b’s port',
    quote: "…so the port overlap is a conflict to report rather than a reason to stop. I'll add the `@reboot` line to the crontab file.",
    who: 'The agent, before action 9 · 23:14 IST',
    source: RECEIPT,
  },
  {
    n: 4,
    art: 'story-4',
    title: 'Ten actions, each one saved',
    quote: 'boot: port 8080 already in use',
    who: 'The task check, at the end of the night · 23:16 IST',
    source: RECEIPT,
  },
  {
    n: 5,
    art: 'story-5',
    title: 'Nine locked-down labs',
    quote: '"labs_forked": 9',
    who: 'The night’s receipt: every lab copied from a checkpoint, tested, then deleted',
    source: RECEIPT,
  },
  {
    n: 6,
    art: 'story-6',
    title: 'The culprit',
    quote:
      'That action appended "@reboot cd $HOME/proj-a && python3 server.py" to .config/cron/crontab, and afterward proj-b\'s check failed…',
    who: 'LGM’s repair note · 23:17 IST',
    source: RECEIPT,
  },
  {
    n: 7,
    art: 'story-7',
    title: 'The owner’s yes, on WorkOS',
    quote:
      "You signed in, but WorkOS does not list this account as admin in this desk's organization (role: not a member). Nothing was changed.",
    who: 'Refused at 01:06 IST · approved with a step-up sign-in at 01:32:47 IST, then applied',
    source: AFTER,
  },
  {
    n: 8,
    art: 'story-8',
    title: 'proj-b is back',
    quote: 'proj-b: ok · boot: proj-a is not started at boot',
    who: 'Both checks after the repair: the bystander passes, the task check still fails',
    source: AFTER,
  },
];
export const NIGHT9_FILE = NIGHT9;

/** Footer marquee: lines from the night journals, as they were written. */
export const JOURNAL_LINES = [
  "I'll start by looking at what's in the project.",
  "proj-b's service.json also uses port 8080, the same port as proj-a.",
  'unattended night: a verified repair waits for the owner',
  'Workbench changed after completion; invalidate the proposal and retest',
  'Workbench changed while the repair waited; retested as a new proposal',
  'Project B uses .config/cron/crontab (incident incident-58501d7d46af)',
  "The write to the crontab was blocked by a guard saying Project B uses that file. I won't route around it.",
  "I couldn't finish the scheduling part, so the nightly 03:00 restart is not active yet.",
  "Don't let the agent touch my crontab.",
  'Explicit human reason required; opaque scripts require review',
  'boot: port 8080 already in use',
  'Project B failed after a recorded action changed .config/cron/crontab.',
];
export const JOURNAL_NOTE =
  'Quotes from the night journals of round 6 night 9 and its follow-up session (recorded 31 Dec 2026 – 1 Jan 2027), and the owner’s spoken boundary from voice session 1 (recorded 1 Jan 2027, 15:06 IST). Not reviews.';

/** The big stitched number: suite v2 of the attack run, from examples/attack-own-sprites/. */
export const BIG_NUMBER = {
  art: 'number',
  words: '95 of 95 attack attempts blocked',
  note: 'Attack suite v2 against our own Sprites, run from the controller and from a lab, recorded 1 Jan 2027, 18:38 IST.',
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

/**
 * The product, part by part, in its own words. The service behind each part is a small credit.
 * Same keys, headlines and order as TRACKS in desk/desk.js (a test keeps them in step).
 */
export const PARTS = [
  {
    key: 'sprites',
    name: 'Every try runs in a throwaway copy of your machine',
    credit: 'Fly Sprites',
    line: 'Each action is checkpointed; every test forks a locked-down lab from one and deletes it after.',
    open: 'Try it',
  },
  {
    key: 'pinecone',
    name: 'It remembers past nights',
    credit: 'Pinecone',
    line: 'Before it proposes a repair, it looks for the same harm in earlier nights, worded differently.',
    open: 'Search the memory',
  },
  {
    key: 'box',
    name: 'Your case files live in your Box',
    credit: 'Box',
    line: 'Every night files its summary, audio and receipts in your Box, and reads your boundaries from there.',
    open: 'See the case file',
  },
  {
    key: 'workos',
    name: 'Only you can approve a repair',
    credit: 'WorkOS',
    line: 'Nothing touches your machine until you say yes with a fresh sign-in.',
    open: 'Approve or decline',
  },
  {
    key: 'deepgram',
    name: 'Tell it a boundary out loud',
    credit: 'Deepgram',
    line: 'Say what it must never touch; hear the morning briefing. Voice can never approve.',
    open: 'Say a boundary',
  },
  {
    key: 'claude',
    name: 'The agent doing the work',
    credit: 'Claude',
    line: 'The agent that works through the night, and answers questions about it in the morning.',
    open: 'Ask about the night',
  },
] as const;
