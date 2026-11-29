import * as React from 'react';

import ChartKit, {settings} from '@gravity-ui/chartkit';
import {GravityChartsPlugin} from '@gravity-ui/chartkit/gravity-charts';
import {Alarm, Gear, House, LayoutSideContentLeft, ListUl, Person, Plus} from '@gravity-ui/icons';
import {AsideHeader, FooterItem} from '@gravity-ui/navigation';
import {Button, Label, Table, Text} from '@gravity-ui/uikit';
import {useNavigate, useParams} from 'react-router-dom';

import {BrandMark, PRODUCT_NAME} from '../Brand/Brand';
import {useSeriesColors} from '../Charts/palette';

import {ConnectDialog} from './ConnectDialog';
import {HOME_NAME, PHRASES, SPEAKERS, clock, relative, requestsPerHour} from './demo-data';

import logoUrl from '../../assets/logo.png';

import './Dashboard.scss';

settings.set({plugins: [GravityChartsPlugin], lang: 'ru'});

// «Мой дом» объединяет колонки, дома и комнаты; график и фразы — в журнале.
// Настройки — внизу меню, вместе с аккаунтом.
const SECTIONS = [
    {id: 'home', title: 'Мой дом', icon: House},
    {id: 'alarms', title: 'Будильники', icon: Alarm},
    {id: 'log', title: 'Журнал запросов', icon: ListUl},
] as const;

const TITLES: Record<string, string> = {settings: 'Настройки'};

export function Dashboard() {
    const navigate = useNavigate();
    const {section = 'home'} = useParams<{section?: string}>();
    const [compact, setCompact] = React.useState(false);
    const go = (id: string) => navigate(id === 'home' ? '/app' : `/app/${id}`);

    const menuItems = SECTIONS.map((s) => ({
        id: s.id,
        title: s.title,
        icon: s.icon,
        current: s.id === section,
        onItemClick: () => go(s.id),
    }));

    return (
        <AsideHeader
            logo={{
                text: PRODUCT_NAME,
                iconSrc: logoUrl,
                iconSize: 28,
                onClick: () => navigate('/'),
            }}
            compact={compact}
            onChangeCompact={setCompact}
            // Стандартная стрелка внизу почти не видна — сворачиваем пунктом наверху.
            hideCollapseButton
            subheaderItems={[
                {
                    id: 'collapse',
                    title: compact ? 'Развернуть меню' : 'Свернуть меню',
                    icon: LayoutSideContentLeft,
                    onItemClick: () => setCompact(!compact),
                },
            ]}
            menuItems={menuItems}
            renderFooter={({compact: isCompact}) => (
                <React.Fragment>
                    <FooterItem
                        id="settings"
                        compact={isCompact}
                        title="Настройки"
                        icon={Gear}
                        current={section === 'settings'}
                        onItemClick={() => go('settings')}
                    />
                    <FooterItem
                        id="account"
                        compact={isCompact}
                        title="Ольга Ким"
                        icon={Person}
                        onItemClick={() => navigate('/login')}
                    />
                </React.Fragment>
            )}
            renderContent={() => (
                <div className="console">
                    {section === 'home' && <HomePage />}
                    {section === 'log' && <LogPage />}
                    {section !== 'home' && section !== 'log' && (
                        <SketchPage
                            id={section}
                            title={
                                SECTIONS.find((s) => s.id === section)?.title ??
                                TITLES[section] ??
                                'Раздел'
                            }
                        />
                    )}
                </div>
            )}
        />
    );
}

export function PageHeader({
    title,
    sub,
    actions,
}: {
    title: string;
    sub?: string;
    actions?: React.ReactNode;
}) {
    return (
        <header className="console__header">
            <div>
                <Text as="h1" variant="header-2" className="console__title">
                    {title}
                </Text>
                {sub && (
                    <Text as="p" variant="body-2" color="secondary" className="console__sub">
                        {sub}
                    </Text>
                )}
            </div>
            {actions && <div className="console__actions">{actions}</div>}
        </header>
    );
}

function HomePage() {
    const [connectOpen, setConnectOpen] = React.useState(false);
    const online = SPEAKERS.filter((s) => s.online).length;
    const rooms = [...new Set(SPEAKERS.map((s) => s.room))];

    return (
        <>
            <PageHeader
                title="Мой дом"
                sub={`Дом «${HOME_NAME}». Колонок: ${SPEAKERS.length}, в сети: ${online}`}
                actions={
                    <Button view="action" size="l" onClick={() => setConnectOpen(true)}>
                        <Button.Icon>
                            <Plus />
                        </Button.Icon>
                        Подключить колонку
                    </Button>
                }
            />

            {rooms.map((room) => (
                <section key={room} className="console__block" aria-label={room}>
                    <Text as="h2" variant="subheader-3" className="console__block-title">
                        {room}
                    </Text>
                    <Table
                        className="console__table"
                        width="max"
                        data={SPEAKERS.filter((s) => s.room === room)}
                        getRowDescriptor={(s) => ({id: s.id})}
                        columns={[
                            {
                                id: 'name',
                                name: 'Колонка',
                                template: (s) => (
                                    <div>
                                        <Text variant="subheader-1">{s.model}</Text>
                                        <Text as="div" variant="caption-2" color="secondary">
                                            {s.name}
                                        </Text>
                                    </div>
                                ),
                            },
                            {
                                id: 'state',
                                name: 'Состояние',
                                template: (s) =>
                                    s.online ? (
                                        <Label theme="success">В сети</Label>
                                    ) : (
                                        <Label theme="unknown">Не в сети</Label>
                                    ),
                            },
                            {
                                id: 'volume',
                                name: 'Громкость',
                                width: 180,
                                template: (s) => (
                                    <div className="console__volume">
                                        <span
                                            className="console__volume-bar"
                                            role="meter"
                                            aria-label="Громкость"
                                            aria-valuemin={0}
                                            aria-valuemax={100}
                                            aria-valuenow={s.volume}
                                        >
                                            <span style={{width: `${s.volume}%`}} />
                                        </span>
                                        <Text variant="body-1" color="secondary">
                                            {s.volume}
                                        </Text>
                                    </div>
                                ),
                            },
                            {
                                id: 'last',
                                name: 'Последний запрос',
                                template: (s) => relative(s.lastRequest),
                            },
                            {
                                id: 'fw',
                                name: 'Прошивка',
                                align: 'end',
                                template: (s) => s.firmware,
                            },
                        ]}
                    />
                </section>
            ))}

            <ConnectDialog open={connectOpen} onClose={() => setConnectOpen(false)} />
        </>
    );
}

function PhrasesTable({rows}: {rows: typeof PHRASES}) {
    return (
        <Table
            className="console__table"
            width="max"
            data={rows}
            columns={[
                {id: 'at', name: 'Время', width: 80, template: (p) => clock(p.at)},
                {id: 'speaker', name: 'Колонка', width: 120, template: (p) => p.speaker},
                {id: 'text', name: 'Фраза', template: (p) => `«${p.text}»`},
                {
                    id: 'answer',
                    name: 'Ответ',
                    template: (p) => p.answer || <Text color="secondary">Без ответа</Text>,
                },
                {id: 'skill', name: 'Навык', width: 120, template: (p) => <code>{p.skill}</code>},
                {
                    id: 'ms',
                    name: 'Обработка',
                    width: 110,
                    align: 'end',
                    template: (p) => `${p.ms} мс`,
                },
            ]}
        />
    );
}

function LogPage() {
    const colors = useSeriesColors();
    return (
        <>
            <PageHeader title="Журнал запросов" />
            <section className="console__block" aria-labelledby="chart-title">
                <Text
                    as="h2"
                    variant="subheader-3"
                    id="chart-title"
                    className="console__block-title"
                >
                    Запросы за сутки
                </Text>
                <div className="console__chart">
                    <ChartKit
                        type="gravity-charts"
                        data={{
                            series: {
                                data: requestsPerHour().map((s, i) => ({
                                    type: 'line',
                                    lineWidth: 2,
                                    name: s.name,
                                    color: colors[i],
                                    data: s.points,
                                })),
                            },
                            xAxis: {type: 'datetime'},
                            yAxis: [{min: 0}],
                            legend: {enabled: true},
                        }}
                    />
                </div>
            </section>

            <section className="console__block" aria-label="Фразы">
                <PhrasesTable rows={PHRASES} />
            </section>
        </>
    );
}

// Пустые разделы — формула VK «Здесь пока нет …» (vk_ru_web_strings.json).
const EMPTY: Record<string, string> = {alarms: 'Здесь пока нет будильников'};

function SketchPage({id, title}: {id: string; title: string}) {
    return (
        <>
            <PageHeader title={title} />
            {EMPTY[id] && (
                <section className="console__empty">
                    <BrandMark size={40} />
                    <Text as="p" variant="body-2" color="secondary">
                        {EMPTY[id]}
                    </Text>
                </section>
            )}
        </>
    );
}
