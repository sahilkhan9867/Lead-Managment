import type { ReactNode } from "react";

type NavItem = { href: string; label: string };

export function AppShell({
  children,
  navigation = [],
}: {
  children: ReactNode;
  navigation?: NavItem[];
}) {
  return (
    <div className="app-shell">
      <header className="app-header">
        <a className="app-brand" href="/" aria-label="FM Global Logistics home">
          FM Global Logistics
        </a>
        {navigation.length > 0 && (
          <nav aria-label="Main navigation" className="app-navigation">
            {navigation.map((item) => (
              <a href={item.href} key={item.href}>{item.label}</a>
            ))}
          </nav>
        )}
      </header>
      <main className="app-main">{children}</main>
    </div>
  );
}
