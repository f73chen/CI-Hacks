"use client";

import Link from "next/link";
import { useDemo } from "./demo-state";
import { Doctor, Nurse, PatientView } from "./views";
import { PatientReportsPanel } from "./patient";
import type { Role } from "../lib/contracts";
import styles from "./admin-shell.module.css";

const roles = [
  { name: "Doctor", path: "/doctor", purpose: "Admission and clinical review" },
  { name: "Nurse", path: "/nurse", purpose: "Bedside monitoring" },
  { name: "Patient", path: "/patient", purpose: "Symptom reporting" }
];

export function Workspace({ role }: { role: Role }) {
  const { loaded, loadDemo } = useDemo();
  const roleName = role[0].toUpperCase() + role.slice(1);

  return <div className={styles.shell}>
    <header className={styles.header}>
      <div className={styles.headerInner}>
        <Link href="/admin" className={styles.brand}>GlycoGuard</Link>
        <nav aria-label="Demo navigation" className={styles.navigation}>
          <Link href="/admin" aria-current={role === "admin" ? "page" : undefined}>
            {role === "admin" ? "Admin" : "Back to Admin"}
          </Link>
        </nav>
        <span className={styles.currentRole}>{roleName} view · demo</span>
      </div>
    </header>
    <div className={styles.container}>
      <aside className={styles.notice}><strong>Research prototype</strong> · Synthetic data only · Clinician review required</aside>
      <main>
        {role === "admin" ? <Admin /> : loaded ? <>
          {(role === "nurse" || role === "patient") && <div className="page-title">
            <div className="eyebrow">{role === "patient" ? "Your hospital stay" : "Inpatient diabetes · synthetic case"}</div>
            <h1>{role === "nurse" ? "Bedside monitoring" : "How are you feeling?"}</h1>
            <p>{role === "nurse" ? "Review the case and record observations from this stay." : "Tell your nurse about anything you feel now."}</p>
          </div>}
          {role === "doctor" ? <Doctor /> : role === "nurse" ? <Nurse /> : <PatientView />}
        </> : <section className={styles.empty}>
          <h1>No case loaded</h1>
          <p>Load the synthetic case to open the {role} view.</p>
          <button className="primary" onClick={() => loadDemo(true)}>Load Mrs. Gupta’s case</button>
        </section>}
      </main>
    </div>
  </div>;
}

function Admin() {
  const { loaded, loadDemo, data } = useDemo();

  return <div className={styles.admin}>
    <div className={styles.title}>
      <div>
        <p className={styles.kicker}>Demo control</p>
        <h1>Admin</h1>
      </div>
    </div>

    <section className={styles.caseSection} aria-labelledby="case-heading">
      <div className={styles.caseInfo}>
        <h2 id="case-heading">Current case</h2>
        {loaded ? <>
          <p className={styles.patient}>{data.patient.name || "Name unknown"} <span>· {data.patient.age === null ? "Age unknown" : `${data.patient.age} years`}</span></p>
          <p>{data.patient.diagnosis || "Diagnosis unknown"}</p>
        </> : <p>No case loaded</p>}
      </div>
      <div className={styles.caseActions}>
        <span className={styles.status} role="status">{loaded ? "Demo case loaded" : "No active case"}</span>
        <button className={loaded ? "secondary" : "primary"} onClick={() => loadDemo(true)}>
          {loaded ? "Reset demo" : "Load demo case"}
        </button>
      </div>
    </section>

    <section className={styles.workspaceSection} aria-labelledby="workspaces-heading">
      <h2 id="workspaces-heading">Workspaces</h2>
      <div className={styles.roleList}>
        {roles.map(({ name, path, purpose }) => <Link href={path} className={styles.roleRow} key={name}
          onClick={() => { if (!loaded) loadDemo(true); }}>
          <span className={styles.roleDescription}><strong>{name}</strong><span>{purpose}</span></span>
          <span className={styles.openRole}>Open <span aria-hidden="true">→</span></span>
        </Link>)}
      </div>
    </section>

    <PatientReportsPanel />
  </div>;
}
