import * as React from 'react';

import {Moon, Sun} from '@gravity-ui/icons';
import {Button, Icon, ThemeProvider} from '@gravity-ui/uikit';

import './Theme.scss';

type Theme = 'light' | 'dark';

const STORAGE_KEY = 'theme';

const ThemeContext = React.createContext<{theme: Theme; toggle: () => void}>({
    theme: 'light',
    toggle: () => {},
});

// Выбор пользователя хранится в браузере; по умолчанию тёмная.
function initialTheme(): Theme {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    return saved === 'light' ? 'light' : 'dark';
}

export function AppThemeProvider({children}: {children: React.ReactNode}) {
    const [theme, setTheme] = React.useState<Theme>(initialTheme);

    const value = React.useMemo(
        () => ({
            theme,
            toggle: () => {
                const next = theme === 'dark' ? 'light' : 'dark';
                window.localStorage.setItem(STORAGE_KEY, next);
                setTheme(next);
            },
        }),
        [theme],
    );

    return (
        <ThemeContext.Provider value={value}>
            <ThemeProvider theme={theme} lang="ru">
                {children}
            </ThemeProvider>
        </ThemeContext.Provider>
    );
}

export function useAppTheme() {
    return React.useContext(ThemeContext);
}

export function themeToggleText(theme: Theme) {
    return theme === 'dark' ? 'Светлая тема' : 'Тёмная тема';
}

export function themeToggleIcon(theme: Theme) {
    return theme === 'dark' ? Sun : Moon;
}

export function ThemeToggle({size = 'l'}: {size?: 'l' | 'xl'}) {
    const {theme, toggle} = useAppTheme();
    const text = themeToggleText(theme);
    return (
        <Button view="flat" size={size} onClick={toggle} title={text} aria-label={text}>
            <Icon data={themeToggleIcon(theme)} size={size === 'xl' ? 22 : 18} />
        </Button>
    );
}
