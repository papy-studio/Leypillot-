import { useEffect, useRef, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import Header from "./Header";
import Sidebar from "./Sidebar";

function AppLayout() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [search, setSearch] = useState("");
  const searchRef = useRef(null);
  const menuButtonRef = useRef(null);
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    const handleSearchShortcut = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", handleSearchShortcut);
    return () => window.removeEventListener("keydown", handleSearchShortcut);
  }, []);

  useEffect(() => {
    if (!mobileOpen) return undefined;
    const handleMenuKeydown = (event) => {
      if (event.key === "Escape") {
        setMobileOpen(false);
        menuButtonRef.current?.focus();
      }
    };
    window.addEventListener("keydown", handleMenuKeydown);
    return () => window.removeEventListener("keydown", handleMenuKeydown);
  }, [mobileOpen]);

  return (
    <div className="app-shell">
      <Sidebar mobileOpen={mobileOpen} onNavigate={() => setMobileOpen(false)} />
      <div className="main-area">
        <Header
          menuButtonRef={menuButtonRef}
          mobileMenuOpen={mobileOpen}
          onMenuClick={() => setMobileOpen((open) => !open)}
          search={search}
          searchRef={searchRef}
          onSearchChange={setSearch}
          onNotificationsClick={() => navigate("/alertes")}
        />
        <main className="page-content" key={location.pathname}>
          <Outlet context={{ search }} />
        </main>
      </div>
    </div>
  );
}

export default AppLayout;
