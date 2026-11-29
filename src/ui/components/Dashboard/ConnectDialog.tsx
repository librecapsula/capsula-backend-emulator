import * as React from 'react';

import {Dialog, SegmentedRadioGroup, Text, TextInput} from '@gravity-ui/uikit';

import {SetupSignal} from '../SetupSignal/SetupSignal';

type Method = 'sound' | 'code';
type Stage = 'form' | 'ready' | 'playing' | 'done' | 'wifi-error' | 'failed';

// Тексты экранов взяты с marusia.vk.com (/start, /code) дословно там, где подходят нам.
const TEXT = {
    wifiIntro:
        'Введите название и пароль сети Wi‑Fi (SSID), к которой вы хотите подключить колонку.',
    wifiOpen: 'Если сеть без пароля, оставьте поле пароля пустым.',
    wifiForgot:
        'Если вы не помните название сети, посмотрите его в настройках вашего смартфона или компьютера.',
    readyTitle: 'Настройка колонки звуком',
    ready: 'Всё готово для настройки колонки. Чтобы всё получилось, колонка должна быть на расстоянии 5-10 см от динамиков устройства, с которого вы ведёте настройку. Когда будете готовы, нажмите на кнопку ниже.',
    playing: 'Идёт настройка. Не убирайте устройство от колонки, пока звучит сигнал.',
    doneTitle: 'Готово!',
    done: 'Колонка настроена. Она проверит обновления, а затем вы можете ею пользоваться.',
    wifiErrorTitle: 'Что-то не так с Wi‑Fi',
    wifiError:
        'Проверьте название сети и пароль — возможно, где-то закралась ошибка. Если это не поможет, напишите в поддержку',
    failedTitle: 'Не удалось',
    failed: 'Пожалуйста, попробуйте ещё раз или напишите в поддержку',
    // Дословно с marusia.vk.com/code.
    codeIntro: 'Введите код, отображаемый на экране устройства.',
    codeDone: 'Колонка подключена к вашему аккаунту. Настройки и будильники сохранились.',
};

function Message({title, children}: {title?: string; children: React.ReactNode}) {
    return (
        <div className="connect__pane">
            {title && (
                <Text as="h3" variant="subheader-3" className="connect__title">
                    {title}
                </Text>
            )}
            <Text as="p" variant="body-2">
                {children}
            </Text>
        </div>
    );
}

/**
 * Подключение колонки — два способа, как у VK:
 *  - звуком (новая или после сброса): create_xtoken → сигнал → attach_xtoken;
 *  - по коду (device/attach_ticket/resolve_code): колонка уже настроена,
 *    перенос в этот аккаунт без перенастройки.
 * В демо запросов нет: пароль короче 8 символов показывает ошибку Wi‑Fi,
 * код 000000 — экран «Не удалось».
 */
export function ConnectDialog({open, onClose}: {open: boolean; onClose: () => void}) {
    const [method, setMethod] = React.useState<Method>('sound');
    const [stage, setStage] = React.useState<Stage>('form');
    const [ssid, setSsid] = React.useState('');
    const [psk, setPsk] = React.useState('');
    const [code, setCode] = React.useState('');
    const [error, setError] = React.useState('');

    React.useEffect(() => {
        if (stage !== 'playing') {
            return undefined;
        }
        const t = setTimeout(() => setStage('done'), 4000);
        return () => clearTimeout(t);
    }, [stage]);

    const reset = () => {
        setStage('form');
        setError('');
    };

    const close = () => {
        reset();
        onClose();
    };

    const apply = () => {
        setError('');
        if (stage === 'wifi-error' || stage === 'failed') {
            reset();
            return;
        }
        if (method === 'sound') {
            if (stage === 'ready') {
                setStage('playing');
                return;
            }
            if (!ssid.trim()) {
                setError('Введите название сети Wi‑Fi');
                return;
            }
            // WPA2 не бывает короче 8 символов: так колонка не подключится.
            setStage(psk && psk.length < 8 ? 'wifi-error' : 'ready');
            return;
        }
        const digits = code.replace(/\s/g, '');
        if (!/^\d{6}$/.test(digits)) {
            setError('Код должен состоять из шести цифр');
            return;
        }
        setStage(digits === '000000' ? 'failed' : 'done');
    };

    const footer = () => {
        if (stage === 'done') {
            return <Dialog.Footer textButtonApply="Готово" onClickButtonApply={close} />;
        }
        if (stage === 'playing') {
            return <Dialog.Footer textButtonCancel="Отмена" onClickButtonCancel={close} />;
        }
        let applyText = 'Продолжить';
        if (stage === 'ready') {
            applyText = 'Начать';
        } else if (stage === 'wifi-error' || stage === 'failed') {
            applyText = 'Подключить заново';
        } else if (method === 'code') {
            applyText = 'Подключить';
        }
        return (
            <Dialog.Footer
                textButtonApply={applyText}
                textButtonCancel="Отмена"
                onClickButtonApply={apply}
                onClickButtonCancel={close}
            />
        );
    };

    return (
        <Dialog open={open} onClose={close} size="m" aria-labelledby="connect-title">
            <Dialog.Header caption="Подключить колонку" id="connect-title" />
            <Dialog.Body className="connect">
                {stage === 'form' && (
                    <SegmentedRadioGroup
                        size="l"
                        width="max"
                        value={method}
                        onUpdate={(v) => {
                            setMethod(v as Method);
                            reset();
                        }}
                        options={[
                            {value: 'sound', content: 'Звуком'},
                            {value: 'code', content: 'По коду'},
                        ]}
                    />
                )}

                {method === 'sound' && stage === 'form' && (
                    <div className="connect__pane">
                        <Text as="p" variant="body-2" color="secondary">
                            {TEXT.wifiIntro} {TEXT.wifiOpen}
                        </Text>
                        <TextInput
                            size="l"
                            label="Название сети"
                            value={ssid}
                            onUpdate={setSsid}
                            note={TEXT.wifiForgot}
                        />
                        <TextInput
                            size="l"
                            type="password"
                            label="Пароль"
                            value={psk}
                            onUpdate={setPsk}
                        />
                    </div>
                )}

                {stage === 'ready' && <Message title={TEXT.readyTitle}>{TEXT.ready}</Message>}

                {stage === 'playing' && (
                    <div className="connect__pane">
                        <SetupSignal count={48} className="connect__signal" />
                        <Text as="p" variant="body-2">
                            {TEXT.playing}
                        </Text>
                    </div>
                )}

                {stage === 'wifi-error' && (
                    <Message title={TEXT.wifiErrorTitle}>{TEXT.wifiError}</Message>
                )}

                {method === 'code' && stage === 'form' && (
                    <div className="connect__pane">
                        <Text as="p" variant="body-2" color="secondary">
                            {TEXT.codeIntro}
                        </Text>
                        <TextInput
                            size="xl"
                            label="Код на устройстве"
                            placeholder="123 456"
                            value={code}
                            onUpdate={setCode}
                            controlProps={{maxLength: 7, inputMode: 'numeric'}}
                        />
                    </div>
                )}

                {stage === 'failed' && <Message title={TEXT.failedTitle}>{TEXT.failed}</Message>}

                {stage === 'done' && (
                    <Message title={TEXT.doneTitle}>
                        {method === 'sound' ? TEXT.done : TEXT.codeDone}
                    </Message>
                )}

                {error && (
                    <Text
                        as="p"
                        variant="body-2"
                        color="danger"
                        role="alert"
                        className="connect__error"
                    >
                        {error}
                    </Text>
                )}
            </Dialog.Body>
            {footer()}
        </Dialog>
    );
}
