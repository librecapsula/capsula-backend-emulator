import type {ServiceConfig} from '@gravity-ui/app-builder';
const port = process.env.APP_PORT ? Number(process.env.APP_PORT) : 3030;

export default (): ServiceConfig => {
    return {
        client: {
            newJsxTransform: true,
            // Оверлей ошибок React Refresh открывает свой сокет — тоже на dev-сервер :3031.
            reactRefresh: (options) => ({
                ...options,
                overlay:
                    typeof options.overlay === 'object'
                        ? {...options.overlay, sockPort: port + 1}
                        : options.overlay,
            }),
            devServer: {
                port: port + 1,
                // Страницу отдаёт сервер на :3030, а HMR-сокет живёт на dev-сервере :3031.
                webSocketClientPort: port + 1,
            },
        },
        server: {
            port,
        },
    };
};
