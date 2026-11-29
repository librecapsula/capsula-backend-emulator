import * as React from 'react';

import ChartKit from '@gravity-ui/chartkit';
import {ChartLine, LayoutSideContentLeft, Magnifier, Person, Shield} from '@gravity-ui/icons';
import {AsideHeader, FooterItem} from '@gravity-ui/navigation';
import {Button, Checkbox, DefinitionList, Label, Table, Text, TextInput} from '@gravity-ui/uikit';
import {Link, useNavigate, useParams, useSearchParams} from 'react-router-dom';

import {PRODUCT_NAME} from '../Brand/Brand';
import {useSeriesColors} from '../Charts/palette';
import {PageHeader} from '../Dashboard/Dashboard';
import {clock, relative} from '../Dashboard/demo-data';

import {
    type AccountRecord,
    type AdminRecord,
    type DeviceRecord,
    EXAMPLE_IDS,
    PERMISSIONS,
    type Permission,
    type PhraseRecord,
    READ_PERMISSION,
    STAFF,
    type Staff,
    TELEMETRY,
    findById,
} from './admin-data';

import logoUrl from '../../assets/logo.png';

import './Admin.scss';
import '../Dashboard/Dashboard.scss';

// Админка сервиса по образцу внутренней у VK: пользователей списком не смотрят,
// всё — по ID; в центре фразы (каждое обращение к Марусе) и телеметрия.
// Права — явные разрешения на раздел или действие (см. PERMISSIONS).
type Section = {
    id: 'search' | 'telemetry' | 'access';
    title: string;
    icon: typeof Magnifier;
    needs: Permission[];
};

const SECTIONS: Section[] = [
    {
        id: 'search',
        title: 'Поиск по ID',
        icon: Magnifier,
        needs: ['phrases.read', 'devices.read', 'accounts.read'],
    },
    {id: 'telemetry', title: 'Телеметрия', icon: ChartLine, needs: ['telemetry.read']},
    {id: 'access', title: 'Доступ', icon: Shield, needs: ['access.manage']},
];

const AccessContext = React.createContext<Set<Permission>>(new Set());

export function Admin() {
    const navigate = useNavigate();
    const {section = 'search'} = useParams<{section?: string}>();
    const [compact, setCompact] = React.useState(false);
    const [staff, setStaff] = React.useState(STAFF);
    // В демо можно открыть админку глазами другого сотрудника.
    const [as, setAs] = React.useState('owner');

    const me = staff.find((x) => x.login === as) ?? staff[0];
    const grants = React.useMemo(() => new Set<Permission>(me.grants), [me]);
    const visible = SECTIONS.filter((x) => x.needs.some((n) => grants.has(n)));
    const current = visible.find((x) => x.id === section) ?? visible[0];
    const go = (id: string) => navigate(id === 'search' ? '/admin' : `/admin/${id}`);

    let content: React.ReactNode = null;
    if (current?.id === 'search') {
        content = <SearchPage />;
    } else if (current?.id === 'telemetry') {
        content = <TelemetryPage />;
    } else if (current?.id === 'access') {
        content = (
            <AccessPage
                staff={staff}
                onChange={setStaff}
                onOpenAs={(login) => {
                    setAs(login);
                    navigate('/admin');
                }}
            />
        );
    }

    return (
        <AccessContext.Provider value={grants}>
            <AsideHeader
                logo={{
                    text: `${PRODUCT_NAME} · админка`,
                    iconSrc: logoUrl,
                    iconSize: 28,
                    onClick: () => navigate('/admin'),
                }}
                compact={compact}
                onChangeCompact={setCompact}
                hideCollapseButton
                subheaderItems={[
                    {
                        id: 'collapse',
                        title: compact ? 'Развернуть меню' : 'Свернуть меню',
                        icon: LayoutSideContentLeft,
                        onItemClick: () => setCompact(!compact),
                    },
                ]}
                menuItems={visible.map((x) => ({
                    id: x.id,
                    title: x.title,
                    icon: x.icon,
                    current: x.id === current?.id,
                    onItemClick: () => go(x.id),
                }))}
                renderFooter={({compact: isCompact}) => (
                    <React.Fragment>
                        {as !== 'owner' && (
                            <FooterItem
                                id="back"
                                compact={isCompact}
                                title="Вернуться"
                                icon={Shield}
                                onItemClick={() => {
                                    setAs('owner');
                                    go('access');
                                }}
                            />
                        )}
                        <FooterItem
                            id="me"
                            compact={isCompact}
                            title={me.login}
                            icon={Person}
                            onItemClick={() => navigate('/app')}
                        />
                    </React.Fragment>
                )}
                renderContent={() => <div className="console">{content}</div>}
            />
        </AccessContext.Provider>
    );
}

function AccessPage({
    staff,
    onChange,
    onOpenAs,
}: {
    staff: Staff[];
    onChange: (next: Staff[]) => void;
    onOpenAs: (login: string) => void;
}) {
    const toggle = (login: string, perm: Permission, on: boolean) =>
        onChange(
            staff.map((x) =>
                x.login === login
                    ? {
                          ...x,
                          grants: on ? [...x.grants, perm] : x.grants.filter((g) => g !== perm),
                      }
                    : x,
            ),
        );

    return (
        <React.Fragment>
            <PageHeader title="Доступ" />
            <Table
                className="console__table admin__access"
                width="max"
                data={staff}
                getRowDescriptor={(x) => ({id: x.login})}
                columns={[
                    {
                        id: 'login',
                        name: 'Сотрудник',
                        template: (x) => (
                            <div>
                                <Text variant="subheader-1">{x.login}</Text>
                                <Text as="div" variant="caption-2" color="secondary">
                                    {x.note}
                                </Text>
                            </div>
                        ),
                    },
                    ...PERMISSIONS.map((perm) => ({
                        id: perm.id,
                        name: () => (
                            <span className="admin__perm-head">
                                <Text variant="caption-2" color="secondary">
                                    {perm.group}
                                </Text>
                                {perm.title}
                            </span>
                        ),
                        align: 'center' as const,
                        width: 120,
                        template: (x: Staff) => (
                            <Checkbox
                                size="l"
                                checked={x.grants.includes(perm.id)}
                                // Владелец не может отнять у себя право выдавать права.
                                disabled={x.login === 'owner' && perm.id === 'access.manage'}
                                onUpdate={(on) => toggle(x.login, perm.id, on)}
                                controlProps={{'aria-label': `${x.login}: ${perm.title}`}}
                            />
                        ),
                    })),
                    {
                        id: 'open',
                        name: '',
                        align: 'end' as const,
                        width: 140,
                        template: (x: Staff) =>
                            x.login === 'owner' ? null : (
                                <Button view="flat" onClick={() => onOpenAs(x.login)}>
                                    Открыть как
                                </Button>
                            ),
                    },
                ]}
            />
        </React.Fragment>
    );
}

/** Ссылка на карточку другого объекта: тот же поиск с другим ID. */
function IdLink({id}: {id: string}) {
    return (
        <Link to={`/admin?id=${encodeURIComponent(id)}`} className="admin__id">
            {id}
        </Link>
    );
}

function SearchPage() {
    const [params, setParams] = useSearchParams();
    const current = params.get('id') ?? '';
    const [query, setQuery] = React.useState(current);

    React.useEffect(() => setQuery(current), [current]);

    const submit = (e: React.FormEvent) => {
        e.preventDefault();
        setParams(query.trim() ? {id: query.trim()} : {});
    };

    const record = findById(current);
    const grants = React.useContext(AccessContext);
    // Без права объект не показываем вовсе — как будто его нет.
    const found = record && grants.has(READ_PERMISSION[record.kind]) ? record : undefined;
    const examples = EXAMPLE_IDS.filter((e) => {
        const r = findById(e.id);
        return r && grants.has(READ_PERMISSION[r.kind]);
    });

    return (
        <React.Fragment>
            <PageHeader
                title="Поиск по ID"
                sub="Введите phrase_id, qid, device_id или account_id"
            />
            <form className="admin__search" onSubmit={submit} role="search">
                <TextInput
                    size="xl"
                    value={query}
                    onUpdate={setQuery}
                    placeholder="Вставьте ID"
                    hasClear
                    autoFocus
                    controlProps={{'aria-label': 'ID для поиска'}}
                />
                <Button type="submit" view="action" size="xl">
                    Найти
                </Button>
            </form>

            {!current && examples.length > 0 && (
                <div className="admin__examples">
                    <Text color="secondary">Примеры:</Text>
                    {examples.map((e) => (
                        <Button
                            key={e.id}
                            view="outlined"
                            size="m"
                            onClick={() => setParams({id: e.id})}
                        >
                            {e.label}
                        </Button>
                    ))}
                </div>
            )}

            {current && !found && (
                <Text as="p" color="secondary" className="admin__empty">
                    Ничего не нашлось по запросу
                </Text>
            )}

            {found && <RecordCard record={found} />}
        </React.Fragment>
    );
}

function RecordCard({record}: {record: AdminRecord}) {
    switch (record.kind) {
        case 'phrase':
            return <PhraseCard p={record} />;
        case 'device':
            return <DeviceCard d={record} />;
        default:
            return <AccountCard a={record} />;
    }
}

function PhraseCard({p}: {p: PhraseRecord}) {
    return (
        <section className="admin__card" aria-labelledby="card-title">
            <div className="admin__card-head">
                <Text as="h2" variant="subheader-3" id="card-title">
                    Фраза
                </Text>
                {p.error ? (
                    <Label theme="danger">
                        {p.error.code} · {p.error.reason}
                    </Label>
                ) : (
                    <Label theme="success">Распознана</Label>
                )}
            </div>
            <DefinitionList nameMaxWidth={160}>
                <DefinitionList.Item name="phrase_id" copyText={p.phraseId}>
                    <code>{p.phraseId}</code>
                </DefinitionList.Item>
                <DefinitionList.Item name="qid" copyText={p.qid}>
                    <code>{p.qid}</code>
                </DefinitionList.Item>
                <DefinitionList.Item name="Время">
                    {clock(p.at)}, {relative(p.at)}
                </DefinitionList.Item>
                <DefinitionList.Item name="Устройство">
                    <IdLink id={p.deviceId} />
                </DefinitionList.Item>
                <DefinitionList.Item name="Аккаунт">
                    <IdLink id={p.accountId} />
                </DefinitionList.Item>
                <DefinitionList.Item name="Распознано">
                    {p.asr ? `«${p.asr}»` : '—'}
                </DefinitionList.Item>
                <DefinitionList.Item name="Навык">
                    <code>{p.skill}</code>
                </DefinitionList.Item>
                <DefinitionList.Item name="Ответ">{p.answer || '—'}</DefinitionList.Item>
                <DefinitionList.Item name="Обработка">
                    {p.totalMs ? `${p.totalMs} мс` : '—'}
                </DefinitionList.Item>
            </DefinitionList>

            <Text as="h3" variant="subheader-2" className="admin__subtitle">
                Цепочка запросов
            </Text>
            <Table
                className="console__table"
                width="max"
                data={p.chain}
                columns={[
                    {id: 'dt', name: 'От начала', width: 120, template: (s) => `+${s.dt} мс`},
                    {id: 'request', name: 'Запрос', template: (s) => <code>{s.request}</code>},
                    {id: 'status', name: 'Статус', template: (s) => <code>{s.status}</code>},
                ]}
            />
        </section>
    );
}

function DeviceCard({d}: {d: DeviceRecord}) {
    return (
        <section className="admin__card" aria-labelledby="card-title">
            <div className="admin__card-head">
                <Text as="h2" variant="subheader-3" id="card-title">
                    Устройство
                </Text>
                {d.online ? (
                    <Label theme="success">В сети</Label>
                ) : (
                    <Label theme="unknown">Не в сети</Label>
                )}
            </div>
            <DefinitionList nameMaxWidth={160}>
                <DefinitionList.Item name="device_id" copyText={d.deviceId}>
                    <code>{d.deviceId}</code>
                </DefinitionList.Item>
                <DefinitionList.Item name="Модель">{d.model}</DefinitionList.Item>
                <DefinitionList.Item name="Прошивка">{d.firmware}</DefinitionList.Item>
                <DefinitionList.Item name="Последний запрос">
                    {relative(d.lastSeen)}
                </DefinitionList.Item>
                <DefinitionList.Item name="Аккаунт">
                    <IdLink id={d.accountId} />
                </DefinitionList.Item>
            </DefinitionList>

            <Text as="h3" variant="subheader-2" className="admin__subtitle">
                Последние фразы
            </Text>
            <Table
                className="console__table"
                width="max"
                data={d.phraseIds.map((id) => findById(id) as PhraseRecord)}
                columns={[
                    {id: 'at', name: 'Время', width: 80, template: (p) => clock(p.at)},
                    {id: 'asr', name: 'Распознано', template: (p) => (p.asr ? `«${p.asr}»` : '—')},
                    {
                        id: 'phraseId',
                        name: 'phrase_id',
                        template: (p) => <IdLink id={p.phraseId} />,
                    },
                ]}
            />
        </section>
    );
}

function AccountCard({a}: {a: AccountRecord}) {
    return (
        <section className="admin__card" aria-labelledby="card-title">
            <div className="admin__card-head">
                <Text as="h2" variant="subheader-3" id="card-title">
                    Аккаунт
                </Text>
            </div>
            <DefinitionList nameMaxWidth={160}>
                <DefinitionList.Item name="account_id" copyText={a.accountId}>
                    <code>{a.accountId}</code>
                </DefinitionList.Item>
                <DefinitionList.Item name="Создан">{relative(a.created)}</DefinitionList.Item>
                <DefinitionList.Item name="Устройства">
                    <span className="admin__ids">
                        {a.deviceIds.map((id) => (
                            <IdLink key={id} id={id} />
                        ))}
                    </span>
                </DefinitionList.Item>
                <DefinitionList.Item name="Фраз за сутки">{a.phrases24h}</DefinitionList.Item>
            </DefinitionList>
        </section>
    );
}

function TelemetryPage() {
    const colors = useSeriesColors();
    const totals = TELEMETRY.errors.map((e) => ({
        code: e.code,
        reason: e.reason,
        total: e.points.reduce((sum, p) => sum + p.y, 0),
    }));

    return (
        <React.Fragment>
            <PageHeader title="Телеметрия" sub="Последние 6 часов, шаг 5 минут" />

            <section className="console__block" aria-labelledby="t-requests">
                <Text
                    as="h2"
                    variant="subheader-3"
                    id="t-requests"
                    className="console__block-title"
                >
                    Запросы за 5 минут
                </Text>
                <div className="console__chart">
                    <ChartKit
                        type="gravity-charts"
                        data={{
                            series: {
                                data: [
                                    {
                                        type: 'line',
                                        lineWidth: 2,
                                        name: 'Запросы',
                                        color: colors[0],
                                        data: TELEMETRY.requests,
                                    },
                                ],
                            },
                            xAxis: {type: 'datetime'},
                            yAxis: [{min: 0}],
                            legend: {enabled: false},
                        }}
                    />
                </div>
            </section>

            <section className="console__block" aria-labelledby="t-errors">
                <Text as="h2" variant="subheader-3" id="t-errors" className="console__block-title">
                    Ошибки по кодам
                </Text>
                <div className="console__chart">
                    <ChartKit
                        type="gravity-charts"
                        data={{
                            series: {
                                data: TELEMETRY.errors.map((e, i) => ({
                                    type: 'line',
                                    lineWidth: 2,
                                    name: String(e.code),
                                    color: colors[i],
                                    data: e.points,
                                })),
                            },
                            xAxis: {type: 'datetime'},
                            yAxis: [{min: 0}],
                            legend: {enabled: true},
                        }}
                    />
                </div>
                <Table
                    className="console__table admin__errors"
                    width="max"
                    data={totals}
                    columns={[
                        {
                            id: 'code',
                            name: 'Код',
                            width: 80,
                            template: (e) => <code>{e.code}</code>,
                        },
                        {id: 'reason', name: 'Причина', template: (e) => e.reason},
                        {id: 'total', name: 'За 6 часов', align: 'end', template: (e) => e.total},
                    ]}
                />
            </section>

            <section className="console__block" aria-labelledby="t-latency">
                <Text as="h2" variant="subheader-3" id="t-latency" className="console__block-title">
                    Время ответа, мс
                </Text>
                <div className="console__chart">
                    <ChartKit
                        type="gravity-charts"
                        data={{
                            series: {
                                data: TELEMETRY.latency.map((l, i) => ({
                                    type: 'line',
                                    lineWidth: 2,
                                    name: l.name,
                                    color: colors[i],
                                    data: l.points,
                                })),
                            },
                            xAxis: {type: 'datetime'},
                            yAxis: [{min: 0}],
                            legend: {enabled: true},
                        }}
                    />
                </div>
            </section>
        </React.Fragment>
    );
}
