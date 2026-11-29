import {BrowserRouter, Navigate, Route, Routes} from 'react-router-dom';

import {Admin} from '../Admin/Admin';
import {Login, Register} from '../Auth/Auth';
import {Dashboard} from '../Dashboard/Dashboard';
import {Landing} from '../Landing/Landing';
import {AppThemeProvider} from '../Theme/Theme';

export function App() {
    return (
        <AppThemeProvider>
            <BrowserRouter future={{v7_startTransition: true, v7_relativeSplatPath: true}}>
                <Routes>
                    <Route path="/" element={<Landing />} />
                    <Route path="/login" element={<Login />} />
                    <Route path="/register" element={<Register />} />
                    <Route path="/app" element={<Dashboard />} />
                    <Route path="/app/:section" element={<Dashboard />} />
                    <Route path="/admin" element={<Admin />} />
                    <Route path="/admin/:section" element={<Admin />} />
                    <Route path="*" element={<Navigate to="/" replace />} />
                </Routes>
            </BrowserRouter>
        </AppThemeProvider>
    );
}
