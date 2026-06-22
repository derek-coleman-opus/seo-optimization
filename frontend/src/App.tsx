import { Link, Route, Routes } from "react-router-dom";
import PageDetail from "./pages/PageDetail";
import Queue from "./pages/Queue";

export default function App() {
  return (
    <div className="app">
      <header className="topbar">
        <Link to="/" className="brand">
          opus.pro <span className="brand-sub">SEO Content Review</span>
        </Link>
      </header>
      <main className="content">
        <Routes>
          <Route path="/" element={<Queue />} />
          <Route path="/pages/:id" element={<PageDetail />} />
        </Routes>
      </main>
    </div>
  );
}
