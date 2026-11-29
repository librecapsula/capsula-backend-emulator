import './SetupSignal.scss';

/**
 * Рисунок звукового сигнала настройки: короткая преамбула и пакеты данных,
 * как у акустического модема, которым телефон передаёт колонке Wi‑Fi и ключ привязки.
 * Детерминированный: одинаковый на каждом рендере.
 */
function bars(count: number): number[] {
    let seed = 7;
    const rnd = () => {
        seed = (seed * 16807) % 2147483647;
        return seed / 2147483647;
    };
    const out: number[] = [];
    for (let i = 0; i < count; i++) {
        const t = i / count;
        if (t < 0.08) {
            out.push(0.85); // преамбула — ровный тон
        } else if (t < 0.11 || (t > 0.52 && t < 0.55)) {
            out.push(0.06); // паузы между пакетами
        } else {
            const symbol = rnd() > 0.5 ? 0.78 : 0.42; // две частоты — два уровня
            out.push(symbol * (0.9 + rnd() * 0.2));
        }
    }
    return out;
}

type Props = {
    /** Число столбиков; по умолчанию под широкий экран. */
    count?: number;
    className?: string;
};

export function SetupSignal({count = 96, className}: Props) {
    const data = bars(count);
    const w = 6;
    const gap = 3;
    const h = 120;
    const width = count * (w + gap);
    return (
        <svg
            className={['setup-signal', className].filter(Boolean).join(' ')}
            viewBox={`0 0 ${width} ${h}`}
            preserveAspectRatio="none"
            role="img"
            aria-label="Звуковой сигнал настройки колонки"
        >
            {data.map((v, i) => {
                const bh = Math.max(3, v * h);
                return (
                    <rect
                        key={i}
                        x={i * (w + gap)}
                        y={(h - bh) / 2}
                        width={w}
                        height={bh}
                        rx={w / 2}
                        style={{animationDelay: `${i * 12}ms`}}
                    />
                );
            })}
        </svg>
    );
}
