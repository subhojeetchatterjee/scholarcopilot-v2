"use client";

import { FormEvent, useEffect, useState } from "react";

import { SiteHeader } from "@/components/SiteHeader";
import { createClient } from "@/lib/supabase/client";
import { isVerifiedGoogleUser } from "@/lib/supabase/identity";

type Profile = {
  degree: string;
  major: string;
  institution: string;
  year_of_study: number;
  country: string;
  state_or_region?: string;
  gender?: string;
  annual_family_income?: number;
};

type Scholarship = {
  title: string;
  provider: string;
  description: string;
  url: string;
  deadline?: string | null;
  amount?: string | null;
  eligibility: string[];
  fee_requested: boolean;
  fee_evidence?: string | null;
  match_score: number;
  match_reason: string;
};

type ScanResult = {
  matches: Scholarship[];
  searched_count: number;
  rejected_count: number;
  warnings: string[];
  summary: string;
};

type Activity = {
  agent: string;
  message: string;
  level?: string;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const DEGREE_OPTIONS = [
  "B.A.",
  "B.Arch.",
  "B.Com.",
  "B.Des.",
  "B.E. / B.Tech.",
  "B.Sc.",
  "BBA",
  "BCA",
  "B.Pharm.",
  "LL.B.",
  "MBBS",
  "Diploma",
  "M.A.",
  "M.Arch.",
  "M.Com.",
  "M.Des.",
  "M.E. / M.Tech.",
  "M.Sc.",
  "MBA",
  "MCA",
  "M.Pharm.",
  "LL.M.",
  "MD / MS",
  "PhD",
  "Other",
];
const FIELD_OPTIONS = [
  "Agriculture",
  "Architecture and Planning",
  "Arts and Humanities",
  "Biological Sciences",
  "Business and Management",
  "Commerce and Finance",
  "Computer Science and IT",
  "Design",
  "Economics",
  "Education",
  "Engineering",
  "Environmental Sciences",
  "Law",
  "Mathematics",
  "Mathematics and Statistics",
  "Medicine and Health Sciences",
  "Natural Sciences",
  "Nursing",
  "Pharmacy",
  "Physical Sciences",
  "Social Sciences",
  "Other",
];
const INDIA_STATES_AND_TERRITORIES = [
  "Andhra Pradesh",
  "Arunachal Pradesh",
  "Assam",
  "Bihar",
  "Chhattisgarh",
  "Goa",
  "Gujarat",
  "Haryana",
  "Himachal Pradesh",
  "Jharkhand",
  "Karnataka",
  "Kerala",
  "Madhya Pradesh",
  "Maharashtra",
  "Manipur",
  "Meghalaya",
  "Mizoram",
  "Nagaland",
  "Odisha",
  "Punjab",
  "Rajasthan",
  "Sikkim",
  "Tamil Nadu",
  "Telangana",
  "Tripura",
  "Uttar Pradesh",
  "Uttarakhand",
  "West Bengal",
  "Andaman and Nicobar Islands",
  "Chandigarh",
  "Dadra and Nagar Haveli and Daman and Diu",
  "Delhi",
  "Jammu and Kashmir",
  "Ladakh",
  "Lakshadweep",
  "Puducherry",
];

export default function Home() {
  const [authUser, setAuthUser] = useState<{ id: string; email: string } | null>(null);
  const [accountChecked, setAccountChecked] = useState(false);
  const [authError, setAuthError] = useState("");
  const [isScanning, setIsScanning] = useState(false);
  const [activities, setActivities] = useState<Activity[]>([]);
  const [result, setResult] = useState<ScanResult | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function checkAccount() {
      try {
        const supabase = createClient();
        const { data, error: sessionError } = await supabase.auth.getSession();
        if (sessionError) throw sessionError;
        const user = data.session?.user;
        if (!isVerifiedGoogleUser(user)) return;

        if (active) {
          setAuthUser({ id: user.id, email: user.email ?? "" });
        }
      } catch (caught) {
        if (active) {
          setAuthError(caught instanceof Error ? caught.message : "Could not verify your account.");
        }
      } finally {
        if (active) setAccountChecked(true);
      }
    }

    void checkAccount();
    return () => {
      active = false;
    };
  }, []);

  async function signOut() {
    setError("");
    try {
      const { error: signOutError } = await createClient().auth.signOut();
      if (signOutError) throw signOutError;
      window.location.assign("/");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not sign out.");
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!authUser) {
      window.location.assign("/signin?next=%2F");
      return;
    }
    const form = new FormData(event.currentTarget);
    const income = String(form.get("annual_family_income") ?? "").trim();
    const profile: Profile = {
      degree: String(form.get("degree") ?? ""),
      major: String(form.get("major") ?? ""),
      institution: String(form.get("institution") ?? ""),
      year_of_study: Number(form.get("year_of_study")),
      country: "India",
      state_or_region: String(form.get("state_or_region") ?? "") || undefined,
      gender: String(form.get("gender") ?? "") || undefined,
      annual_family_income: income ? Number(income) : undefined,
    };

    setIsScanning(true);
    setActivities([]);
    setResult(null);
    setError("");

    try {
      const supabase = createClient();
      const { data: { session }, error: sessionError } = await supabase.auth.getSession();
      if (sessionError) throw sessionError;
      if (!session) {
        window.location.assign("/signin?next=%2F");
        return;
      }
      const response = await fetch(`${API_URL}/scan`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "text/event-stream",
          Authorization: `Bearer ${session.access_token}`,
        },
        body: JSON.stringify(profile),
      });
      if (response.status === 401) {
        window.location.assign("/signin?next=%2F");
        return;
      }
      if (!response.ok) {
        const body = (await response.json()) as { detail?: string };
        throw new Error(body.detail ?? `The request failed (${response.status}).`);
      }
      if (!response.body) throw new Error("The server did not open an event stream.");

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      const handleFrame = (frame: string) => {
        let eventName = "message";
        const dataLines: string[] = [];
        for (const line of frame.split(/\r?\n/)) {
          if (line.startsWith("event:")) eventName = line.slice(6).trim();
          if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
        }
        if (!dataLines.length) return;
        let data: Record<string, unknown>;
        try {
          data = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
        } catch {
          // FIX B3: Skip malformed frames instead of crashing the stream reader.
          return;
        }
        if (eventName === "status") {
          setActivities((previous) => [
            ...previous,
            {
              agent: String(data.agent ?? "System"),
              message: String(data.message ?? ""),
              level: typeof data.level === "string" ? data.level : undefined,
            },
          ]);
        } else if (eventName === "result") {
          setResult(data as unknown as ScanResult);
        } else if (eventName === "error") {
          throw new Error(String(data.message ?? "The scan failed."));
        }
      };

      const MAX_SSE_ITERATIONS = 50;
      let sseIterations = 0;
      while (true) {
        if (sseIterations++ > MAX_SSE_ITERATIONS) {
          throw new Error("The event stream stalled. Please try again.");
        }
        const { done, value } = await reader.read();
        buffer += decoder.decode(value, { stream: !done });
        const frames = buffer.split(/\r?\n\r?\n/);
        buffer = frames.pop() ?? "";
        for (const frame of frames) handleFrame(frame);
        if (done) {
          if (buffer.trim()) handleFrame(buffer);
          break;
        }
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "An unexpected error occurred.");
    } finally {
      setIsScanning(false);
    }
  }

  return (
    <main className="shell">
      <SiteHeader
        active="search"
        account={accountChecked ? authUser : undefined}
        onSignOut={signOut}
      />

      <section className="hero">
        <div className="eyebrow"><span className="sparkle">✳</span> Your next chapter, funded</div>
        <h1>Great work deserves<br /><em>great support.</em></h1>
        <p className="hero-copy">
          Meet your scholarship research team. Three specialist agents search the web,
          verify opportunities, and find the ones that fit you.
        </p>
      </section>

      {authError && <div className="error-banner" role="alert">{authError}</div>}

      <section className="workspace">
        <form className="profile-card" onSubmit={handleSubmit}>
          <div className="card-heading">
            <div>
              <span className="section-index">Your profile</span>
              <h2>Tell us where you are</h2>
            </div>
            <span className="private-note"><span>⌑</span> Private by design</span>
          </div>

          <div className="form-grid">
            <label>
              <span>Degree</span>
              <select name="degree" defaultValue="" required>
                <option value="" disabled>Select a degree</option>
                {DEGREE_OPTIONS.map((degree) => <option key={degree} value={degree}>{degree}</option>)}
              </select>
            </label>
            <label>
              <span>Field of study</span>
              <select name="major" defaultValue="" required>
                <option value="" disabled>Select a field</option>
                {FIELD_OPTIONS.map((field) => <option key={field} value={field}>{field}</option>)}
              </select>
            </label>
            <label className="full-width">
              <span>University or institution</span>
              <input name="institution" placeholder="e.g. Your college or university" required minLength={2} />
            </label>
            <label>
              <span>Year of study</span>
              <select name="year_of_study" defaultValue="2">
                {[1, 2, 3, 4, 5, 6].map((year) => (
                  <option key={year} value={year}>{year}{year === 1 ? "st" : year === 2 ? "nd" : year === 3 ? "rd" : "th"} year</option>
                ))}
              </select>
            </label>
            <label>
              <span>Country</span>
              <input value="India" readOnly aria-readonly="true" />
            </label>
            <label>
              <span>State or region <small>optional</small></span>
              <select name="state_or_region" defaultValue="">
                <option value="">Select a state or territory</option>
                {INDIA_STATES_AND_TERRITORIES.map((state) => <option key={state} value={state}>{state}</option>)}
              </select>
            </label>
            <label>
              <span>Gender <small>optional</small></span>
              <select name="gender" defaultValue="">
                <option value="">Prefer not to say</option>
                <option value="Female">Female</option>
                <option value="Male">Male</option>
                <option value="Non-binary">Non-binary</option>
                <option value="Other">Other</option>
              </select>
            </label>
            <label className="full-width">
              <span>Annual family income <small>optional, INR</small></span>
              <input
                name="annual_family_income"
                type="number"
                min="0"
                max="1000000"
                step="1000"
                placeholder="e.g. 400000"
              />
              <small>Range: 0 – 1,000,000 INR</small>
            </label>
          </div>

          <button
            className="search-button"
            type={authUser ? "submit" : "button"}
            onClick={authUser ? undefined : () => window.location.assign("/signin?next=%2F")}
            disabled={!accountChecked || isScanning}
          >
            {isScanning
              ? <><span className="button-spinner" /> Agents are working</>
              : authUser
                ? <>Find my scholarships <span>↗</span></>
                : accountChecked
                  ? <>Sign in to find scholarships <span>↗</span></>
                  : "Checking sign-in…"}
          </button>
          <p className="form-footnote">Your profile and final results are saved privately to your dashboard.</p>
        </form>

        <aside className="agent-panel" aria-live="polite">
          <div className="agent-heading">
            <div>
              <span className="section-index">Live research</span>
              <h2>Your research team</h2>
            </div>
            <span className={`scan-state ${isScanning ? "working" : ""}`}>
              <span className="state-dot" />{isScanning ? "Working" : result ? "Complete" : "Standby"}
            </span>
          </div>

          <div className="agent-list">
            <AgentRow number="01" name="The Scavenger" role="Searches & extracts" active={isScanning && (!activities.length || activities.at(-1)?.agent === "Scavenger")} />
            <AgentRow number="02" name="The Auditor" role="Verifies & filters" active={isScanning && activities.at(-1)?.agent === "Auditor"} />
            <AgentRow number="03" name="The Matchmaker" role="Scores your fit" active={isScanning && activities.at(-1)?.agent === "Matchmaker"} />
          </div>

          <div className="terminal">
            <div className="terminal-top"><span>Agent activity</span><span>Live feed</span></div>
            <div className="terminal-body">
              {!activities.length && !isScanning && (
                <p className="terminal-idle"><span>›</span> Your agents are standing by<span className="cursor">_</span></p>
              )}
              {activities.map((activity, index) => (
                <p className={`terminal-line ${activity.level === "warning" ? "warning" : ""}`} key={`${index}-${activity.message}`}>
                  <span className="terminal-agent">[{activity.agent}]</span> {activity.message}
                </p>
              ))}
              {isScanning && <p className="terminal-pulse"><span className="cursor">_</span></p>}
            </div>
          </div>
          <div className="agent-footer"><span>Built on Google ADK</span><span>Tavily and Jina Reader</span></div>
        </aside>
      </section>

      {error && <div className="error-banner" role="alert"><span>!</span>{error}</div>}

      {result && (
        <section className="results-section">
          <div className="results-header">
            <div>
              <span className="section-index">Your shortlist</span>
              <h2>{result.matches.length ? "Opportunities worth a closer look." : "Your next search starts here."}</h2>
              <p>{result.summary}</p>
            </div>
            <div className="result-stats">
              <span><strong>{result.matches.length}</strong> matches</span>
              <span><strong>{result.searched_count}</strong> sources read</span>
              <span><strong>{result.rejected_count}</strong> filtered out</span>
            </div>
          </div>
          {result.warnings.length > 0 && (
            <div className="warnings">
              {result.warnings.map((warning, index) => <p key={index}><span>!</span>{warning}</p>)}
            </div>
          )}
          <div className="scholarship-grid">
            {result.matches.map((scholarship, index) => (
              <article className="scholarship-card" key={`${scholarship.url}-${index}`}>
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
          <p className="results-disclaimer">AI-generated research can be incomplete. Confirm eligibility, deadlines, and application requirements with the scholarship provider before applying.</p>
        </section>
      )}

      <footer className="site-footer"><span>ScholarCopilot <span className="brand-light">V2</span></span><span>Built to make the search feel a little less like searching.</span></footer>
    </main>
  );
}

function AgentRow({
  number,
  name,
  role,
  active,
}: {
  number: string;
  name: string;
  role: string;
  active: boolean;
}) {
  return (
    <div className={`agent-row ${active ? "agent-active" : ""}`}>
      <span className="agent-number">{number}</span>
      <span className="agent-icon">{number === "01" ? "⌕" : number === "02" ? "◈" : "✳"}</span>
      <span className="agent-name">{name}<small>{role}</small></span>
      <span className="agent-status">{active ? "● Running" : "○ Ready"}</span>
    </div>
  );
}
