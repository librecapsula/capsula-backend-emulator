import {Link} from 'react-router-dom';

import logoUrl from '../../assets/logo.png';

import './Brand.scss';

declare global {
    interface Window {
        __DATA__?: {productName?: string};
    }
}

/** Название сервиса. Задаётся на сервере в .env (PRODUCT_NAME). */
export const PRODUCT_NAME = window.__DATA__?.productName || 'Крыса';

/** Логотип — зелёная крыса (src/ui/assets/logo.png, 256×256). */
export function BrandMark({size = 28}: {size?: number}) {
    return <img src={logoUrl} width={size} height={size} alt="" className="brand-mark" />;
}

/** Логотип с названием. size="l" — для шапки главной. */
export function Brand({size = 'm'}: {size?: 'm' | 'l'}) {
    return (
        <Link to="/" className={`brand brand_size_${size}`}>
            <BrandMark size={size === 'l' ? 44 : 28} />
            <span className="brand__name">{PRODUCT_NAME}</span>
        </Link>
    );
}
