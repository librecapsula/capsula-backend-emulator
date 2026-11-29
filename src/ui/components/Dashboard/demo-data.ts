// Демо-данные без API. Значения взяты из проекта эмулятора: модель, прошивка,
// навыки и формат журнала совпадают с тем, что отдаёт сервер.

export type Speaker = {
    id: string;
    name: string;
    model: string;
    room: string;
    online: boolean;
    volume: number; // general.master_volume
    firmware: string;
    lastRequest: string; // ISO
};

export const HOME_NAME = 'Квартира';

export const SPEAKERS: Speaker[] = [
    {
        id: ':c:d:capsula_mini:062c748a53da584a3d707cbad82b30ff',
        name: 'VK Capsula Mini-EB20',
        model: 'VK Капсула Мини',
        room: 'Кухня',
        online: true,
        volume: 15,
        firmware: '44.90',
        lastRequest: minutesAgo(2),
    },
    {
        id: ':c:d:capsula_neo:9a41f0c2d6e84b1fa0c3b7d55e21aa10',
        name: 'VK Capsula Neo-31C7',
        model: 'VK Капсула Нео',
        room: 'Детская',
        online: false,
        volume: 30,
        firmware: '3.5',
        lastRequest: minutesAgo(60 * 26),
    },
];

export type Phrase = {
    at: string;
    speaker: string;
    text: string;
    answer: string;
    skill: string;
    ms: number;
};

export const PHRASES: Phrase[] = [
    {
        at: minutesAgo(2),
        speaker: 'Кухня',
        text: 'сколько времени',
        answer: `Сейчас ${clock(minutesAgo(2))}`,
        skill: 'time',
        ms: 41,
    },
    {
        at: minutesAgo(9),
        speaker: 'Кухня',
        text: 'поставь будильник на семь утра',
        answer: 'Завела будильник на 07:00',
        skill: 'alarm_ds',
        ms: 63,
    },
    {
        at: minutesAgo(23),
        speaker: 'Кухня',
        text: 'сколько будет два плюс два',
        answer: 'Будет 4.',
        skill: 'calc',
        ms: 38,
    },
    {
        at: minutesAgo(47),
        speaker: 'Кухня',
        text: 'подбрось монетку',
        answer: 'Орёл!',
        skill: 'coin',
        ms: 35,
    },
    {
        at: minutesAgo(80),
        speaker: 'Кухня',
        text: 'расскажи анекдот',
        answer: '— Маруся, расскажи что-нибудь умное. — 42.',
        skill: 'humor',
        ms: 52,
    },
    {
        at: minutesAgo(60 * 26),
        speaker: 'Детская',
        text: 'громче',
        answer: '',
        skill: 'volume_up',
        ms: 29,
    },
];

/** Запросы по часам за последние сутки, по каждой колонке. */
export function requestsPerHour(): {name: string; points: {x: number; y: number}[]}[] {
    const now = Date.now();
    const hour = 3600_000;
    const kitchen = [0, 0, 0, 0, 0, 0, 2, 9, 6, 3, 2, 4, 5, 3, 2, 3, 4, 6, 11, 14, 9, 7, 3, 1];
    const kids = [0, 0, 0, 0, 0, 0, 0, 4, 2, 0, 0, 0, 0, 0, 1, 3, 5, 4, 6, 3, 0, 0, 0, 0];
    const toPoints = (arr: number[]) =>
        arr.map((y, i) => ({x: now - (arr.length - 1 - i) * hour, y}));
    return [
        {name: 'Кухня', points: toPoints(kitchen)},
        {name: 'Детская', points: toPoints(kids)},
    ];
}

function minutesAgo(m: number): string {
    return new Date(Date.now() - m * 60_000).toISOString();
}

const rtf = new Intl.RelativeTimeFormat('ru', {numeric: 'auto'});

/** «2 минуты назад», «вчера» — для таблиц. */
export function relative(iso: string): string {
    const diffMin = Math.round((new Date(iso).getTime() - Date.now()) / 60_000);
    if (Math.abs(diffMin) < 60) {
        return rtf.format(diffMin, 'minute');
    }
    const diffH = Math.round(diffMin / 60);
    if (Math.abs(diffH) < 24) {
        return rtf.format(diffH, 'hour');
    }
    return rtf.format(Math.round(diffH / 24), 'day');
}

export function clock(iso: string): string {
    return new Date(iso).toLocaleTimeString('ru', {hour: '2-digit', minute: '2-digit'});
}
