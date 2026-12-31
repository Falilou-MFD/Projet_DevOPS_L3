import React from 'react';
import { NavLink } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

function Layout({ children }) {
    const { isAuthenticated, logout } = useAuth();

    return (
        <>
            <header className="header">
                <div className="logo">
                <img
                    src="/logo.png"
                    alt="Logo Woyofal XAM-XAM"
                    style={{
                        height: '30px',
                        marginRight: '9px',
                    }}
                />
                Woyofal XAM-XAM
                </div>
                {isAuthenticated && (
                    <nav className="nav-links">
                        <NavLink to="/simulation">Simulation</NavLink>
                        <NavLink to="/historique">Historique</NavLink>
                        <NavLink to="/recommandation">Recommandation</NavLink>
                        <button onClick={logout}>Déconnexion</button>
                    </nav>
                )}
            </header>
            <main className="App">
                {children}
            </main>
        </>
    );
}

export default Layout;