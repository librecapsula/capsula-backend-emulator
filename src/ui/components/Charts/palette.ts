import {useAppTheme} from '../Theme/Theme';

// Цвета серий для графиков. Стандартная палитра Gravity Charts на тёмном фоне
// не проходит проверку (слишком светлые голубой и салатовый), поэтому берём
// проверенную тройку — своя ступень для каждой темы, порядок фиксированный.
// Проверено scripts/validate_palette.js на фонах #ffffff и #221d22:
// различимость при дальтонизме ΔE ≥ 9. В светлой теме бирюзовый ниже 3:1
// к фону — поэтому у графиков всегда легенда и подсказка, у ошибок — таблица.
const SERIES = {
    light: ['#2a78d6', '#eb6834', '#1baf7a'],
    dark: ['#3987e5', '#d95926', '#199e70'],
} as const;

export function useSeriesColors(): readonly string[] {
    const {theme} = useAppTheme();
    return SERIES[theme];
}
