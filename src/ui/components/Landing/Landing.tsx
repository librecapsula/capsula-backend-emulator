import * as React from 'react';

import {Button, Text, Link as UILink} from '@gravity-ui/uikit';
import {Link} from 'react-router-dom';

import {Brand} from '../Brand/Brand';
import {SetupSignal} from '../SetupSignal/SetupSignal';

import './Landing.scss';

// Главная — для обычного человека: без скриптов и технических слов.
// Шаг «Готово!» — дословно со страницы marusia.vk.com/start.
// Адрес репозитория — заменить на настоящий.
const SOURCE_URL = 'https://github.com/';

const STEPS = [
    {
        title: 'Аккаунт',
        text: 'Создайте аккаунт. Понадобятся только логин и пароль.',
    },
    {
        title: 'Приложение',
        text: 'Установите приложение и войдите в него с этим аккаунтом.',
    },
    {
        title: 'Колонка',
        text: 'Добавьте колонку в приложении — так же, как раньше.',
    },
    {
        title: 'Готово!',
        text: 'Колонка настроена. Она проверит обновления, а затем вы можете ею пользоваться.',
    },
];

const FEATURES = [
    {
        title: 'История запросов',
        text: 'Что вы спрашивали у колонки и что она ответила. Видите только вы.',
    },
    {
        title: 'Будильники и таймеры',
        text: '«Маруся, поставь будильник по будням на 8 утра», «Маруся, поставь таймер на 20 минут». Все будильники и таймеры видны в аккаунте.',
    },
    {
        title: 'Дома и комнаты',
        text: 'Распределите колонки по домам и комнатам, чтобы их было проще найти.',
    },
    {
        title: 'Колонка с рук',
        text: 'Купили колонку у другого человека? Сбрасывать её не нужно: добавьте её в приложении, и она перейдёт в ваш аккаунт.',
    },
];

/**
 * Промо-ролик с крысой: 640×640, 8 с, прозрачный фон (WebM с альфа-каналом).
 * Играет один раз и замирает на последнем кадре: в начале крыса маленькая,
 * при повторе по кругу она бы каждый раз «сжималась». При «меньше движения»
 * сразу показываем последний кадр.
 */
function PromoVideo() {
    const ref = React.useRef<HTMLVideoElement>(null);

    React.useEffect(() => {
        const video = ref.current;
        if (!video) {
            return;
        }
        if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
            const showLast = () => {
                video.currentTime = video.duration;
            };
            if (video.readyState >= 1) {
                showLast();
            } else {
                video.addEventListener('loadedmetadata', showLast, {once: true});
            }
            return;
        }
        video.play().catch(() => {});
    }, []);

    return (
        <div className="landing__promo" aria-hidden="true">
            <video ref={ref} src="/media/krysa-promo.webm" muted playsInline preload="auto" />
        </div>
    );
}

export function Landing() {
    return (
        <div className="landing">
            <header className="landing__top">
                <Brand size="l" />
                <nav className="landing__actions" aria-label="Аккаунт">
                    <Button view="flat" size="xl" component={Link} to="/login">
                        Войти
                    </Button>
                    <Button view="action" size="xl" component={Link} to="/register">
                        Создать аккаунт
                    </Button>
                </nav>
            </header>

            <main>
                <section className="landing__hero">
                    <div className="landing__lead">
                        <Text as="h1" variant="display-2" className="landing__title">
                            <span className="landing__accent">Бесплатное</span> облако для Капсулы
                        </Text>
                        <Text as="p" variant="body-3" color="secondary" className="landing__intro">
                            Колонка работает как раньше, а в личном кабинете видно всё: будильники,
                            комнаты и что вы у неё спрашивали.
                        </Text>
                        <div className="landing__cta">
                            <Button view="action" size="xl" component={Link} to="/register">
                                Создать аккаунт
                            </Button>
                            <Button view="outlined" size="xl" component={Link} to="/login">
                                Войти
                            </Button>
                        </div>
                    </div>

                    <PromoVideo />

                    <figure className="landing__signal">
                        <SetupSignal />
                        <Text as="figcaption" variant="caption-2" color="secondary">
                            Так звучит настройка колонки звуком: телефон передаёт колонке название и
                            пароль сети Wi‑Fi
                        </Text>
                    </figure>
                </section>

                <section className="landing__section" aria-labelledby="steps-title">
                    <Text as="h2" variant="header-2" id="steps-title">
                        Как перейти
                    </Text>
                    <Text
                        as="p"
                        variant="body-2"
                        color="secondary"
                        className="landing__section-lead"
                    >
                        Всего пара минут — и колонкой можно будет пользоваться
                    </Text>
                    <ol className="landing__steps">
                        {STEPS.map((s, i) => (
                            <li key={s.title} className="landing__step">
                                <span className="landing__step-num" aria-hidden="true">
                                    {i + 1}
                                </span>
                                <Text as="h3" variant="subheader-3">
                                    {s.title}
                                </Text>
                                <Text as="p" variant="body-2" color="secondary">
                                    {s.text}
                                </Text>
                            </li>
                        ))}
                    </ol>
                </section>

                <section className="landing__section" aria-labelledby="features-title">
                    <Text as="h2" variant="header-2" id="features-title">
                        Что есть в аккаунте
                    </Text>
                    <dl className="landing__features">
                        {FEATURES.map((f) => (
                            <div key={f.title} className="landing__feature">
                                <Text as="dt" variant="subheader-2">
                                    {f.title}
                                </Text>
                                <Text as="dd" variant="body-2" color="secondary">
                                    {f.text}
                                </Text>
                            </div>
                        ))}
                    </dl>
                </section>
            </main>

            <footer className="landing__footer">
                <div className="landing__footer-note">
                    <Text as="p" variant="caption-2" color="secondary">
                        Сервис не связан с VK. Маруся и VK Капсула — продукты VK.
                    </Text>
                    <UILink href={SOURCE_URL} target="_blank" rel="noopener noreferrer">
                        Исходный код
                    </UILink>
                </div>
            </footer>
        </div>
    );
}
