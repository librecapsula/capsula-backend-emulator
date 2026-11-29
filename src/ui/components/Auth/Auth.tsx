import * as React from 'react';

import {Button, Checkbox, Text, TextInput} from '@gravity-ui/uikit';
import {Link, useNavigate} from 'react-router-dom';

import {Brand, PRODUCT_NAME} from '../Brand/Brand';

import './Auth.scss';

// Те же правила, что у сервера на /authorize (emulator/emu/oauth_handlers.py).
const USERNAME_RE = /^[A-Za-z0-9_.@+-]{3,64}$/;

type Errors = Partial<Record<'firstName' | 'username' | 'password' | 'form', string>>;

function AuthLayout({title, children}: {title: string; children: React.ReactNode}) {
    return (
        <div className="auth">
            <header className="auth__top">
                <Brand />
            </header>
            <main className="auth__main">
                <Text as="h1" variant="display-1" className="auth__title">
                    {title}
                </Text>
                {children}
            </main>
        </div>
    );
}

export function Login() {
    const navigate = useNavigate();
    const [username, setUsername] = React.useState('');
    const [password, setPassword] = React.useState('');
    const [errors, setErrors] = React.useState<Errors>({});

    const submit = (e: React.FormEvent) => {
        e.preventDefault();
        const next: Errors = {};
        if (!username) {
            next.username = 'Введите логин';
        }
        if (!password) {
            next.password = 'Введите пароль';
        }
        setErrors(next);
        if (Object.keys(next).length === 0) {
            navigate('/app');
        } // демо: без запроса к серверу
    };

    return (
        <AuthLayout title={`Вход в «${PRODUCT_NAME}»`}>
            <form className="auth__form" onSubmit={submit} noValidate>
                <TextInput
                    size="xl"
                    label="Логин"
                    autoComplete="username"
                    value={username}
                    onUpdate={setUsername}
                    validationState={errors.username ? 'invalid' : undefined}
                    errorMessage={errors.username}
                    autoFocus
                />
                <TextInput
                    size="xl"
                    type="password"
                    label="Пароль"
                    autoComplete="current-password"
                    value={password}
                    onUpdate={setPassword}
                    validationState={errors.password ? 'invalid' : undefined}
                    errorMessage={errors.password}
                />
                <Checkbox size="xl" defaultChecked>
                    Сохранить вход
                </Checkbox>
                <Button type="submit" view="action" size="xl" width="max">
                    Войти
                </Button>
            </form>
            <Text as="p" variant="body-3" color="secondary" className="auth__switch">
                Нет аккаунта? <Link to="/register">Создать аккаунт</Link>
            </Text>
        </AuthLayout>
    );
}

export function Register() {
    const navigate = useNavigate();
    const [firstName, setFirstName] = React.useState('');
    const [lastName, setLastName] = React.useState('');
    const [username, setUsername] = React.useState('');
    const [password, setPassword] = React.useState('');
    const [errors, setErrors] = React.useState<Errors>({});

    const submit = (e: React.FormEvent) => {
        e.preventDefault();
        const next: Errors = {};
        if (!firstName.trim()) {
            next.firstName = 'Введите имя';
        }
        if (!USERNAME_RE.test(username)) {
            next.username = 'Логин — от 3 до 64 символов: латинские буквы, цифры и знаки _ . @ + -';
        }
        if (password.length < 8) {
            next.password = 'Пароль должен быть не короче 8 символов';
        }
        setErrors(next);
        if (Object.keys(next).length === 0) {
            navigate('/app');
        } // демо: без запроса к серверу
    };

    return (
        <AuthLayout title="Создать аккаунт">
            <form className="auth__form" onSubmit={submit} noValidate>
                <div className="auth__row">
                    <TextInput
                        size="xl"
                        label="Имя"
                        autoComplete="given-name"
                        value={firstName}
                        onUpdate={setFirstName}
                        validationState={errors.firstName ? 'invalid' : undefined}
                        errorMessage={errors.firstName}
                        autoFocus
                    />
                    <TextInput
                        size="xl"
                        label="Фамилия"
                        autoComplete="family-name"
                        value={lastName}
                        onUpdate={setLastName}
                    />
                </div>
                <TextInput
                    size="xl"
                    label="Логин"
                    autoComplete="username"
                    value={username}
                    onUpdate={setUsername}
                    validationState={errors.username ? 'invalid' : undefined}
                    errorMessage={errors.username}
                />
                <TextInput
                    size="xl"
                    type="password"
                    label="Пароль"
                    autoComplete="new-password"
                    value={password}
                    onUpdate={setPassword}
                    validationState={errors.password ? 'invalid' : undefined}
                    errorMessage={errors.password}
                />
                <Button type="submit" view="action" size="xl" width="max">
                    Создать аккаунт
                </Button>
                <Text as="p" variant="body-1" color="secondary" className="auth__hint">
                    Нажимая «Создать аккаунт», вы принимаете пользовательское соглашение и политику
                    конфиденциальности
                </Text>
            </form>
            <Text as="p" variant="body-3" color="secondary" className="auth__switch">
                Уже есть аккаунт? <Link to="/login">Войти</Link>
            </Text>
        </AuthLayout>
    );
}
