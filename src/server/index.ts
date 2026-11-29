import path from 'node:path';

import {createLayoutPlugin, createRenderFunction} from '@gravity-ui/app-layout';
import {ExpressKit} from '@gravity-ui/expresskit';
import {NodeKit} from '@gravity-ui/nodekit';

const nodekit = new NodeKit({});

const port = process.env.APP_PORT ? Number(process.env.APP_PORT) : 3030;

const renderLayout = createRenderFunction([
    createLayoutPlugin({
        manifest: 'dist/public/build/assets-manifest.json',
        publicPath: `http://localhost:${port + 1}/build/`,
    }),
]);

// Название сервиса: задаётся в .env (PRODUCT_NAME), попадает в <title> и в клиент
// через window.__DATA__. APP_NAME не берём — его использует nodekit для логов.
const productName = process.env.PRODUCT_NAME || 'Крыса';

// Одна и та же страница приложения на всех адресах: маршруты разбирает React Router.
const renderApp = (_req: unknown, res: {send: (body: string) => unknown}) => {
    res.send(
        renderLayout({
            title: productName,
            data: {productName},
            icon: {type: 'image/png', sizes: '64x64', href: '/favicon.png'},
            lang: 'ru',
            pluginsOptions: {layout: {name: 'capsula-frontend-app'}},
        }),
    );
};

// Иконки вкладки и ярлыка. app-layout по умолчанию ставит <link rel="icon" href="/favicon.png">.
type SendFile = {sendFile: (p: string) => unknown};
const asset = (file: string) => (_req: unknown, res: SendFile) => {
    res.sendFile(path.resolve('src/ui/assets', file));
};

const app = new ExpressKit(nodekit, {
    'GET /favicon.png': asset('favicon.png'),
    'GET /apple-touch-icon.png': asset('apple-touch-icon.png'),
    'GET /media/krysa-promo.webm': asset('krysa-promo.webm'),
    'GET /': renderApp,
    'GET /login': renderApp,
    'GET /register': renderApp,
    'GET /app': renderApp,
    'GET /app/:section': renderApp,
    'GET /admin': renderApp,
    'GET /admin/:section': renderApp,
});

app.run();
