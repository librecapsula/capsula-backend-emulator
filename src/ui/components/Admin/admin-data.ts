// Демо-данные админки без API. Устройство как в эмуляторе: обращение к Марусе —
// «фраза»; всё ищется по ID, аккаунты обезличены (только ID, без имени и логина).
// Статусы /phrase/add и коды ошибок — настоящие значения VK.

export type ChainStep = {dt: number; request: string; status: string};

export type PhraseRecord = {
    kind: 'phrase';
    phraseId: string;
    qid: string;
    deviceId: string;
    accountId: string;
    at: string;
    asr: string;
    skill: string;
    answer: string;
    totalMs: number;
    error?: {code: number; reason: string};
    chain: ChainStep[];
};

export type DeviceRecord = {
    kind: 'device';
    deviceId: string;
    model: string;
    firmware: string;
    accountId: string;
    online: boolean;
    lastSeen: string;
    phraseIds: string[];
};

export type AccountRecord = {
    kind: 'account';
    accountId: string;
    created: string;
    deviceIds: string[];
    phrases24h: number;
};

export type AdminRecord = PhraseRecord | DeviceRecord | AccountRecord;

const ago = (min: number) => new Date(Date.now() - min * 60_000).toISOString();

const DEVICE = ':c:d:capsula_mini:062c748a53da584a3d707cbad82b30ff';
const ACCOUNT = '7c1e0b9a4f3d2e61';

const okChain = (chunks: number, recognizedAt: number, total: number): ChainStep[] => [
    ...Array.from({length: chunks - 1}, (_, i) => ({
        dt: i * 120,
        request: `POST /phrase/add · чанк ${i}`,
        status: '0 OKAY_GO_ON',
    })),
    {
        dt: (chunks - 1) * 120,
        request: `POST /phrase/add · чанк ${chunks - 1}`,
        status: '3 END_OF_PHRASE',
    },
    {dt: recognizedAt, request: '—', status: '5 PHRASE_RECOGNIZED'},
    {dt: recognizedAt + total, request: 'GET /phrase/result', status: '200'},
];

const PHRASES: PhraseRecord[] = [
    {
        kind: 'phrase',
        phraseId: 'b41f2c7e9a0d4e5f8c1b3a6d7e9f0a12',
        qid: '5e8a1c3f7b2d4a6e9c0f1b3d5a7e9c21',
        deviceId: DEVICE,
        accountId: ACCOUNT,
        at: ago(2),
        asr: 'сколько времени',
        skill: 'time',
        answer: 'Сейчас 02:15',
        totalMs: 41,
        chain: okChain(6, 640, 41),
    },
    {
        kind: 'phrase',
        phraseId: 'c92d4e1f0a3b4c5d6e7f8a9b0c1d2e33',
        qid: '9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c44',
        deviceId: DEVICE,
        accountId: ACCOUNT,
        at: ago(9),
        asr: 'поставь будильник на семь утра',
        skill: 'alarm_ds',
        answer: 'Завела будильник на 07:00',
        totalMs: 63,
        chain: okChain(9, 1010, 63),
    },
    {
        kind: 'phrase',
        phraseId: 'e07a6b5c4d3e2f1a0b9c8d7e6f5a4b55',
        qid: '1f2e3d4c5b6a79880a1b2c3d4e5f6a66',
        deviceId: DEVICE,
        accountId: ACCOUNT,
        at: ago(31),
        asr: '',
        skill: '—',
        answer: '',
        totalMs: 0,
        error: {code: 4019, reason: 'Stream expired or not exists'},
        chain: [
            {dt: 0, request: 'POST /phrase/add · чанк 0', status: '0 OKAY_GO_ON'},
            {dt: 120, request: 'POST /phrase/add · чанк 1', status: '0 OKAY_GO_ON'},
            {dt: 31_000, request: 'POST /phrase/add · чанк 2', status: '400 · 4019'},
        ],
    },
];

const DEVICES: DeviceRecord[] = [
    {
        kind: 'device',
        deviceId: DEVICE,
        model: 'VK Капсула Мини',
        firmware: '44.90',
        accountId: ACCOUNT,
        online: true,
        lastSeen: ago(2),
        phraseIds: PHRASES.map((p) => p.phraseId),
    },
];

const ACCOUNTS: AccountRecord[] = [
    {
        kind: 'account',
        accountId: ACCOUNT,
        created: ago(60 * 24 * 12),
        deviceIds: [DEVICE],
        phrases24h: 87,
    },
];

/** Точный поиск по любому ID: phrase_id, qid, device_id, account_id. */
export function findById(raw: string): AdminRecord | undefined {
    const id = raw.trim();
    if (!id) {
        return undefined;
    }
    return (
        PHRASES.find((p) => p.phraseId === id || p.qid === id) ??
        DEVICES.find((d) => d.deviceId === id) ??
        ACCOUNTS.find((a) => a.accountId === id)
    );
}

export const EXAMPLE_IDS = [
    {label: 'phrase_id', id: PHRASES[0].phraseId},
    {label: 'фраза с ошибкой', id: PHRASES[2].phraseId},
    {label: 'device_id', id: DEVICE},
    {label: 'account_id', id: ACCOUNT},
];

// Телеметрия за 6 часов, шаг 5 минут.
const STEP = 5 * 60_000;
const POINTS = 72;

function series(fn: (i: number) => number) {
    const now = Math.floor(Date.now() / STEP) * STEP;
    return Array.from({length: POINTS}, (_, i) => ({
        x: now - (POINTS - 1 - i) * STEP,
        y: Math.max(0, Math.round(fn(i))),
    }));
}

const wave = (i: number, period: number, phase = 0) => Math.sin((i / period) * Math.PI * 2 + phase);

export const TELEMETRY = {
    requests: series((i) => 140 + 60 * wave(i, 48) + 15 * wave(i, 7, 1)),
    errors: [
        {code: 4012, reason: 'Authentication failed', points: series((i) => 3 + 2 * wave(i, 11))},
        {
            code: 4013,
            reason: 'You must have an admin session to do this',
            points: series((i) => 1 + wave(i, 17, 2)),
        },
        {
            code: 4019,
            reason: 'Stream expired or not exists',
            points: series((i) => 2 + 2 * wave(i, 9, 4) + (i > 50 && i < 56 ? 9 : 0)),
        },
    ],
    latency: [
        {name: 'p50', points: series((i) => 45 + 6 * wave(i, 13))},
        {
            name: 'p95',
            points: series((i) => 180 + 40 * wave(i, 13, 1) + (i > 50 && i < 56 ? 220 : 0)),
        },
    ],
};

// Доступ: права выдаются явно, на раздел или действие. Что не выдано — запрещено.
export const PERMISSIONS = [
    {id: 'phrases.read', group: 'Поиск', title: 'Фразы'},
    {id: 'devices.read', group: 'Поиск', title: 'Устройства'},
    {id: 'accounts.read', group: 'Поиск', title: 'Аккаунты'},
    {id: 'telemetry.read', group: 'Телеметрия', title: 'Графики'},
    {id: 'devices.unbind', group: 'Действия', title: 'Отвязать устройство'},
    {id: 'access.manage', group: 'Доступ', title: 'Выдавать права'},
] as const;

export type Permission = (typeof PERMISSIONS)[number]['id'];

export type Staff = {login: string; note: string; grants: Permission[]};

export const STAFF: Staff[] = [
    {
        login: 'owner',
        note: 'Владелец',
        grants: PERMISSIONS.map((p) => p.id),
    },
    {
        login: 'support',
        note: 'Поддержка',
        grants: ['phrases.read', 'devices.read', 'telemetry.read'],
    },
    {
        login: 'analyst',
        note: 'Аналитик',
        grants: ['telemetry.read'],
    },
];

/** Какое право нужно, чтобы открыть карточку найденного объекта. */
export const READ_PERMISSION = {
    phrase: 'phrases.read',
    device: 'devices.read',
    account: 'accounts.read',
} as const satisfies Record<AdminRecord['kind'], Permission>;
