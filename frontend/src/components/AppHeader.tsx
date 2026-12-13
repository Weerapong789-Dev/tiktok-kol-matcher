interface Props {
  active: "home" | "history";
  onNavigateHome: () => void;
  onNavigateHistory: () => void;
}

export function AppHeader({ active, onNavigateHome, onNavigateHistory }: Props) {
  return (
    <header className="app-header">
      <button type="button" className="app-header-brand" onClick={onNavigateHome}>
        <span className="app-header-badge">4R</span>
        <span className="app-header-title">
          KOL Scout Pro
          <span className="app-header-tagline">TikTok creator intelligence</span>
        </span>
      </button>
      <nav className="app-header-nav">
        <button
          type="button"
          className={`app-header-tab ${active === "home" ? "is-active" : ""}`}
          onClick={onNavigateHome}
        >
          New analysis
        </button>
        <button
          type="button"
          className={`app-header-tab ${active === "history" ? "is-active" : ""}`}
          onClick={onNavigateHistory}
        >
          History
        </button>
      </nav>
    </header>
  );
}
