"use client";

import { useEffect, useState } from "react";
import AuthScreen, { type Student } from "../components/auth-screen";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const navigation = [
  { label: "Overview", icon: "⌂" },
  { label: "My Materials", icon: "▤" },
  { label: "Ask AI", icon: "✳" },
  { label: "Progress", icon: "↗" },
  { label: "Study Plan", icon: "☷" },
];

const materials = [
  {
    name: "Biology — Cell Structure",
    detail: "PDF document · 24 pages",
    date: "Uploaded recently",
    status: "Ready",
    color: "purple",
    icon: "▤",
  },
  {
    name: "Physics — Motion & Force",
    detail: "PDF document · 18 pages",
    date: "Uploaded recently",
    status: "Ready",
    color: "blue",
    icon: "▤",
  },
  {
    name: "Chemistry — Atomic Structure",
    detail: "PDF document · 32 pages",
    date: "Uploaded recently",
    status: "Processing",
    color: "orange",
    icon: "▤",
  },
];

const topics = [
  { name: "Cell Biology", score: 86, status: "Strong", color: "green" },
  { name: "Organic Chemistry", score: 42, status: "Needs work", color: "red" },
  { name: "Motion & Force", score: 68, status: "Developing", color: "orange" },
];

export default function Home() {
  const [activePage, setActivePage] = useState("Overview");
  const [user, setUser] = useState<Student | null>(null);
  const [authChecked, setAuthChecked] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function restoreSession() {
      const savedToken = window.localStorage.getItem("gapfinder_token");

      if (!savedToken) {
        if (!cancelled) setAuthChecked(true);
        return;
      }

      try {
        const response = await fetch(`${API_URL}/api/auth/me`, {
          headers: { Authorization: `Bearer ${savedToken}` },
        });

        if (!response.ok) throw new Error("Session expired");

        const profile = (await response.json()) as Student;
        if (!cancelled) setUser(profile);
      } catch {
        window.localStorage.removeItem("gapfinder_token");
      } finally {
        if (!cancelled) setAuthChecked(true);
      }
    }

    void restoreSession();
    return () => { cancelled = true; };
  }, []);

  function handleAuthenticated(student: Student, accessToken: string) {
    window.localStorage.setItem("gapfinder_token", accessToken);
    setUser(student);
  }

  function handleLogout() {
    window.localStorage.removeItem("gapfinder_token");
    setUser(null);
    setActivePage("Overview");
  }

  if (!authChecked) {
    return (
      <main className="auth-screen">
        <section className="auth-card">
          <div className="brand">
            <span className="brand-mark">G</span>
            <span className="brand-name">GapFinder<span> AI</span></span>
          </div>
          <p className="muted">Preparing your learning workspace...</p>
        </section>
      </main>
    );
  }

  if (!user) {
    return <AuthScreen onAuthenticated={handleAuthenticated} />;
  }

  const studentInitial = user.name.trim().charAt(0).toUpperCase() || "S";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#">
          <span className="brand-mark">G</span>
          <span className="brand-name">
            GapFinder<span> AI</span>
          </span>
        </a>

        <div className="nav-label">Workspace</div>

        <nav aria-label="Main navigation">
          {navigation.map((item) => (
            <button
              key={item.label}
              type="button"
              onClick={() => setActivePage(item.label)}
              className={`nav-item ${activePage === item.label ? "active" : ""}`}
            >
              <span className="nav-icon">{item.icon}</span>
              {item.label}
              {item.label === "Ask AI" && (
                <span className="nav-new">AI</span>
              )}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <div className="avatar">{studentInitial}</div>
            <div>
              <div style={{ fontSize: 12, fontWeight: 700 }}>{user.name}</div>
              <div className="muted" style={{ fontSize: 11, marginTop: 3 }}>
                {user.email}
              </div>
            </div>
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb">
            Workspace <span>/</span> {activePage}
          </div>
          <div className="topbar-right">
            <span className="date-label">Your learning space</span>
            <button type="button" className="text-button" onClick={handleLogout}>Sign out</button>
            <div className="avatar avatar-small">{studentInitial}</div>
          </div>
        </header>

        <div className="page-content">
          <section className="welcome-row">
            <div>
              <div className="eyebrow">YOUR LEARNING WORKSPACE</div>
              <h1 className="page-title">Welcome back, {user.name} <span>✦</span></h1>
              <p className="page-subtitle">
                Understand what you know, discover what you don&apos;t, and learn smarter.
              </p>
            </div>
            <button
              className="primary-button"
              type="button"
              onClick={() => document.getElementById("upload-material")?.click()}
            >
              <span>＋</span> Upload material
            </button>
          </section>

          <section className="stats-grid" aria-label="Learning statistics">
            <article className="panel stat-card">
              <div className="stat-top">
                <span className="stat-icon violet">▤</span>
                <span className="stat-caption">YOUR LIBRARY</span>
              </div>
              <div className="stat-number">03</div>
              <div className="stat-label">Study materials</div>
              <div className="stat-foot">Documents in your workspace</div>
            </article>

            <article className="panel stat-card">
              <div className="stat-top">
                <span className="stat-icon blue">◎</span>
                <span className="stat-caption">KNOWLEDGE CHECK</span>
              </div>
              <div className="stat-number">12</div>
              <div className="stat-label">Topics discovered</div>
              <div className="stat-foot">Across your study materials</div>
            </article>

            <article className="panel stat-card">
              <div className="stat-top">
                <span className="stat-icon green">↗</span>
                <span className="stat-caption">YOUR PROGRESS</span>
              </div>
              <div className="stat-number">68<span className="stat-unit">%</span></div>
              <div className="stat-label">Average mastery</div>
              <div className="stat-foot">Demo learning data</div>
            </article>

            <article className="panel stat-card">
              <div className="stat-top">
                <span className="stat-icon orange">◷</span>
                <span className="stat-caption">STUDY HABIT</span>
              </div>
              <div className="stat-number">04</div>
              <div className="stat-label">Study sessions</div>
              <div className="stat-foot">Demo activity this week</div>
            </article>
          </section>

          <section className="focus-banner">
            <div className="focus-symbol">✳</div>
            <div className="focus-copy">
              <div className="focus-eyebrow">YOUR NEXT BEST STEP</div>
              <h2>Turn your weak spots into strengths.</h2>
              <p>
                Identify topics that need attention and build a revision plan
                around what matters most.
              </p>
            </div>
            <button
              className="focus-button"
              type="button"
              onClick={() => setActivePage("Progress")}
            >
              Explore progress <span>→</span>
            </button>
          </section>

          <section className="content-grid">
            <div className="left-column">
              <div className="section-heading">
                <div>
                  <h2>Your study materials</h2>
                  <p>Keep your learning resources in one place.</p>
                </div>
                <button
                  type="button"
                  className="text-button"
                  onClick={() => setActivePage("My Materials")}
                >
                  View all <span>→</span>
                </button>
              </div>

              <div className="panel materials-panel">
                {materials.map((material, index) => (
                  <div className="material-row" key={material.name}>
                    <div className={`file-icon ${material.color}`}>
                      {material.icon}
                    </div>
                    <div className="material-info">
                      <div className="material-name">{material.name}</div>
                      <div className="material-detail">{material.detail}</div>
                    </div>
                    <div className="material-meta">
                      <span className={`status ${material.status === "Ready" ? "ready" : "processing"}`}>
                        <span className="status-dot" />
                        {material.status}
                      </span>
                      <span className="material-date">{material.date}</span>
                    </div>
                    {index < materials.length - 1 && (
                      <div className="row-divider" />
                    )}
                  </div>
                ))}
                <button
                  type="button"
                  className="add-material"
                  onClick={() => document.getElementById("upload-material")?.click()}
                >
                  <span>＋</span> Add another study material
                </button>
              </div>

              <div className="section-heading topic-heading">
                <div>
                  <h2>Topic insights</h2>
                  <p>A snapshot of your understanding.</p>
                </div>
                <button
                  type="button"
                  className="text-button"
                  onClick={() => setActivePage("Progress")}
                >
                  All topics <span>→</span>
                </button>
              </div>

              <div className="panel topics-panel">
                {topics.map((topic) => (
                  <div className="topic-row" key={topic.name}>
                    <div className="topic-main">
                      <span className="topic-name">{topic.name}</span>
                      <span className={`topic-status ${topic.color}`}>
                        {topic.status}
                      </span>
                    </div>
                    <div className="topic-progress-track">
                      <div
                        className={`topic-progress-fill ${topic.color}`}
                        style={{ width: `${topic.score}%` }}
                      />
                    </div>
                    <span className="topic-score">{topic.score}%</span>
                  </div>
                ))}
                <div className="demo-note">
                  Demo preview — real topic insights will appear after your materials are processed.
                </div>
              </div>
            </div>

            <div className="right-column">
              <div className="section-heading">
                <div>
                  <h2>Ask your study AI</h2>
                  <p>Learn directly from your materials.</p>
                </div>
              </div>

              <div className="panel ai-panel">
                <div className="ai-heading">
                  <div className="ai-avatar">✳</div>
                  <div>
                    <div className="ai-name">GapFinder Assistant</div>
                    <div className="ai-online"><span /> Ready to help</div>
                  </div>
                </div>
                <div className="ai-message">
                  Hi there! I can help you understand concepts from your
                  uploaded study materials.
                  <br /><br />
                  Ask me about a topic, or explore a difficult concept step by step.
                </div>
                <div className="suggestion-label">TRY ASKING</div>
                <button
                  type="button"
                  className="suggestion"
                  onClick={() => setActivePage("Ask AI")}
                >
                  Explain photosynthesis in simple words <span>→</span>
                </button>
                <button
                  type="button"
                  className="suggestion"
                  onClick={() => setActivePage("Ask AI")}
                >
                  What are my weakest topics? <span>→</span>
                </button>
                <button
                  type="button"
                  className="suggestion"
                  onClick={() => setActivePage("Ask AI")}
                >
                  Create a quick revision quiz <span>→</span>
                </button>
                <button
                  type="button"
                  className="ai-action"
                  onClick={() => setActivePage("Ask AI")}
                >
                  Open AI assistant <span>↗</span>
                </button>
              </div>

              <div className="panel tip-panel">
                <div className="tip-icon">✦</div>
                <div className="tip-title">A smarter way to study</div>
                <p>
                  Don&apos;t just reread. Test your understanding, find the gaps,
                  and focus your revision where it counts.
                </p>
              </div>
            </div>
          </section>

          <footer className="dashboard-footer">
            <span>GapFinder AI</span>
            <span>Learn with clarity. Improve with purpose.</span>
          </footer>
        </div>
      </main>

      <input
        id="upload-material"
        type="file"
        accept=".pdf,application/pdf"
        hidden
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) {
            window.alert(`Upload integration is coming next. Selected: ${file.name}`);
            event.target.value = "";
          }
        }}
      />
    </div>
  );
}
