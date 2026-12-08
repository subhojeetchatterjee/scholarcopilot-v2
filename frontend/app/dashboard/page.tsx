"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import { SiteHeader } from "@/components/SiteHeader";
import type { Json, SearchRow } from "@/lib/supabase/database.types";
import { createClient } from "@/lib/supabase/client";
import { isVerifiedGoogleUser } from "@/lib/supabase/identity";

type ProfileSummary = {
  degree: string;
  major: string;
  institution: string;
  year_of_study: number;
  country: string;
  state_or_region?: string;
  gender?: string;
  annual_family_income?: number;
};

type ScholarshipSummary = {
  title: string;
  provider: string;
  description: string;
  url: string;
  deadline?: string | null;
  amount?: string | null;
  match_score: number;
  match_reason: string;
};

type SavedResult = {
  matches: ScholarshipSummary[];
  searched_count: number;
  rejected_count: number;
  warnings: string[];
  summary: string;
};

export default function DashboardPage() {
  const [email, setEmail] = useState("");
  const [savedSearches, setSavedSearches] = useState<SearchRow[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isSigningOut, setIsSigningOut] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function loadDashboard() {
      try {
        const supabase = createClient();
        const { data: { user }, error: userError } = await supabase.auth.getUser();
        if (userError) throw userError;
        if (!isVerifiedGoogleUser(user)) {
          window.location.replace("/signin");
          return;
        }

        const { data, error: searchError } = await supabase
          .from("scholarship_searches")
          .select("*")
          .order("created_at", { ascending: false });
        if (searchError) throw searchError;
        if (active) {
          setEmail(user.email ?? "");
          setSavedSearches(data ?? []);
        }
      } catch (caught) {
        if (active) {
          setError(caught instanceof Error ? caught.message : "Could not load your dashboard.");
        }
      } finally {
        if (active) setIsLoading(false);
      }
    }

    void loadDashboard();
    return () => {
      active = false;
    };
  }, []);

  async function signOut() {
    setIsSigningOut(true);
    setError("");
    try {
      const { error: signOutError } = await createClient().auth.signOut();
      if (signOutError) throw signOutError;
      window.location.assign("/");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not sign out.");
      setIsSigningOut(false);
    }
  }

  return (
    <main className="shell dashboard-page">
      <SiteHeader
        active="dashboard"
        account={email ? { email } : undefined}
        onSignOut={signOut}
        isSigningOut={isSigningOut}
      />

      <section className="dashboard-heading">
        <div>
          <span className="section-index">Your private space</span>
          <h1>Scholarship dashboard</h1>
          <p>Saved searches are visible only to your signed-in Google account.</p>
        </div>
        <Link className="new-search-button" href="/">New search <span>↗</span></Link>
      </section>

      {!isLoading && savedSearches.length > 0 && <DashboardOverview savedSearches={savedSearches} />}

      {error && <div className="error-banner" role="alert">{error}</div>}
      {isLoading ? (
        <div className="dashboard-card" role="status">Loading your saved searches…</div>
      ) : savedSearches.length > 0 ? (
        <section className="saved-search-list" aria-label="Search history">
          <h2 className="history-title">Search history</h2>
          {savedSearches.map((savedSearch, index) => (
            <SavedSearchCard key={savedSearch.id} savedSearch={savedSearch} defaultOpen={index === 0} />
          ))}
        </section>
      ) : (
        <section className="dashboard-card dashboard-empty">
          <h2>No search has been saved yet</h2>
          <p>Your search history will appear here after you start a search.</p>
          <Link className="search-button" href="/">Go to scholarship search <span>↗</span></Link>
        </section>
      )}
      <footer className="site-footer"><Link href="/">ScholarCopilot V2</Link><span>Private scholarship research, saved for you.</span></footer>
    </main>
  );
}

function DashboardOverview({ savedSearches }: { savedSearches: SearchRow[] }) {
  let matches = 0;
  let sources = 0;
  for (const savedSearch of savedSearches) {
    const result = savedSearch.status === "completed" ? readResult(savedSearch.result) : null;
    if (result) {
      matches += result.matches.length;
      sources += result.searched_count;
    }
  }
  return (
    <dl className="dashboard-overview">
      <div><dt>Searches</dt><dd>{savedSearches.length}</dd></div>
      <div><dt>Verified matches</dt><dd>{matches}</dd></div>
      <div><dt>Sources read</dt><dd>{sources}</dd></div>
    </dl>
  );
}

const STATUS_LABEL: Record<string, string> = {
  completed: "Completed",
  failed: "Failed",
  in_progress: "In progress",
};

function formatDate(value: string) {
  return new Date(value).toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function SavedSearchCard({ savedSearch, defaultOpen }: { savedSearch: SearchRow; defaultOpen: boolean }) {
  const profile = readProfile(savedSearch.profile);
  const result = savedSearch.status === "completed" ? readResult(savedSearch.result) : null;
  const [summaryExpanded, setSummaryExpanded] = useState(false);
  const title = profile ? `${profile.degree} · ${profile.major}` : "Scholarship search";

  return (
    <details className="search-item" open={defaultOpen}>
      <summary>
        <div className="search-item-main">
          <span className="search-item-title">{title}</span>
          <span className="search-item-meta">
            {profile?.institution && <>{profile.institution} · </>}
            <time dateTime={savedSearch.created_at}>{formatDate(savedSearch.created_at)}</time>
          </span>
        </div>
        <div className="search-item-side">
          {result && (
            <span className="search-item-count">
              <strong>{result.matches.length}</strong> {result.matches.length === 1 ? "match" : "matches"}
            </span>
          )}
          <span className={`saved-status ${savedSearch.status}`}>
            {STATUS_LABEL[savedSearch.status] ?? savedSearch.status}
          </span>
          <span className="search-item-chevron" aria-hidden="true">⌄</span>
        </div>
      </summary>

      <div className="search-item-body">
        {profile && (
          <ul className="profile-chips" aria-label="Submitted profile">
            <li>Year {profile.year_of_study}</li>
            {profile.state_or_region && <li>{profile.state_or_region}</li>}
            <li>{profile.country}</li>
            {profile.gender && <li>{profile.gender}</li>}
            {profile.annual_family_income !== undefined && (
              <li>Income INR {profile.annual_family_income.toLocaleString("en-IN")}</li>
            )}
          </ul>
        )}

        {savedSearch.status === "in_progress" && (
          <p className="dashboard-message">Your search is still processing. Refresh this page in a moment to see the saved results.</p>
        )}
        {savedSearch.status === "failed" && (
          <p className="dashboard-message failed">
            {savedSearch.failure_message ?? "This search failed. You can start another search whenever you're ready."}
          </p>
        )}
        {savedSearch.status === "completed" && result && (
          <div className="saved-results">
            <div className="result-stats">
              <span><strong>{result.matches.length}</strong> matches</span>
              <span><strong>{result.searched_count}</strong> sources read</span>
              <span><strong>{result.rejected_count}</strong> filtered out</span>
            </div>
            <p className={`saved-summary${summaryExpanded ? " expanded" : ""}`}>{result.summary}</p>
            {result.summary.length > 280 && (
              <button type="button" className="link-button" onClick={() => setSummaryExpanded((value) => !value)}>
                {summaryExpanded ? "Show less" : "Show more"}
              </button>
            )}

            {result.matches.length > 0 ? (
              <div className="scholarship-grid">
                {result.matches.map((scholarship) => (
                  <article className="scholarship-card" key={scholarship.url}>
                    <div className="scholarship-topline">
                      <span className="match-pill">{scholarship.match_score}% match</span>
                      {scholarship.deadline && <span className="deadline">Deadline: {scholarship.deadline}</span>}
                    </div>
                    <span className="provider">{scholarship.provider}</span>
                    <h3>{scholarship.title}</h3>
                    <p className="scholarship-description">{scholarship.description}</p>
                    <div className="match-reason"><span>Why it fits</span><p>{scholarship.match_reason}</p></div>
                    {scholarship.amount && <div className="award-amount">{scholarship.amount}</div>}
                    <a href={scholarship.url} target="_blank" rel="noreferrer">View original opportunity <span>↗</span></a>
                  </article>
                ))}
              </div>
            ) : (
              <div className="dashboard-message no-matches">
                <strong>No verified matches in this search.</strong>
                <span>Try again later or adjust your profile — new scholarship cycles open throughout the year.</span>
              </div>
            )}

            {result.warnings.length > 0 && (
              <details className="auditor-notes">
                <summary>
                  <span>!</span>Auditor notes ({result.warnings.length})
                </summary>
                <div className="warnings">
                  {result.warnings.map((warning, index) => <p key={`${index}-${warning}`}>{warning}</p>)}
                </div>
              </details>
            )}
          </div>
        )}
        {savedSearch.status === "completed" && !result && (
          <p className="dashboard-message">The saved result could not be displayed. Contact support with search ID {savedSearch.id}.</p>
        )}
      </div>
    </details>
  );
}

function isRecord(value: Json | null): value is { [key: string]: Json | undefined } {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function readProfile(value: Json): ProfileSummary | null {
  if (!isRecord(value)) return null;
  const { degree, major, institution, year_of_study, country, state_or_region, gender, annual_family_income } = value;
  if (
    typeof degree !== "string"
    || typeof major !== "string"
    || typeof institution !== "string"
    || typeof year_of_study !== "number"
    || typeof country !== "string"
    || (state_or_region !== undefined && typeof state_or_region !== "string")
    || (gender !== undefined && typeof gender !== "string")
    || (annual_family_income !== undefined && typeof annual_family_income !== "number")
  ) {
    return null;
  }
  return {
    degree,
    major,
    institution,
    year_of_study,
    country,
    ...(typeof state_or_region === "string" ? { state_or_region } : {}),
    ...(typeof gender === "string" ? { gender } : {}),
    ...(typeof annual_family_income === "number" ? { annual_family_income } : {}),
  };
}

function readResult(value: Json | null): SavedResult | null {
  if (!isRecord(value) || typeof value.summary !== "string") return null;
  if (
    !Array.isArray(value.matches)
    || typeof value.searched_count !== "number"
    || typeof value.rejected_count !== "number"
    || !Array.isArray(value.warnings)
  ) {
    return null;
  }
  const warnings: string[] = [];
  for (const warning of value.warnings) {
    if (typeof warning !== "string") return null;
    warnings.push(warning);
  }
  const matches: ScholarshipSummary[] = [];
  for (const match of value.matches) {
    if (!match || typeof match !== "object" || Array.isArray(match)) return null;
    const scholarship = match as { [key: string]: Json | undefined };
    const { title, provider, description, url, deadline, amount, match_score, match_reason } = scholarship;
    if (
      typeof title !== "string"
      || typeof provider !== "string"
      || typeof description !== "string"
      || typeof url !== "string"
      || typeof match_score !== "number"
      || typeof match_reason !== "string"
      || (deadline !== undefined && deadline !== null && typeof deadline !== "string")
      || (amount !== undefined && amount !== null && typeof amount !== "string")
    ) {
      return null;
    }
    try {
      if (!["http:", "https:"].includes(new URL(url).protocol)) return null;
    } catch {
      return null;
    }
    matches.push({
      title,
      provider,
      description,
      url,
      deadline: typeof deadline === "string" ? deadline : null,
      amount: typeof amount === "string" ? amount : null,
      match_score,
      match_reason,
    });
  }
  return {
    matches,
    searched_count: value.searched_count,
    rejected_count: value.rejected_count,
    warnings,
    summary: value.summary,
  };
}
