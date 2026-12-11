"use client";

import Link from "next/link";
import { Activity, ArrowLeft, ArrowRight, ClipboardPlus, HeartHandshake, LayoutDashboard, ShieldCheck, Stethoscope } from "lucide-react";
import { useDemo } from "./demo-state";
import { Doctor, Nurse, PatientView } from "./views";
import { patient, productName } from "../lib/fixture";
import type { Role } from "../lib/contracts";

const roles = [
  { name: "Doctor", path: "/doctor", icon: Stethoscope, detail: "Review the admission, run a trial assessment, and explore the clinical assistant." },
  { name: "Nurse", path: "/nurse", icon: ClipboardPlus, detail: "Review the shared case and log glucose readings and bedside notes." },
  { name: "Patient", path: "/patient", icon: HeartHandshake, detail: "See a plain-language care summary and ask about low blood sugar." }
];

export function Workspace({ role }: { role: Role }) {
  const { loaded, loadDemo } = useDemo();
  const roleName = role[0].toUpperCase() + role.slice(1);

  return <div className="shell">
    <header className="topbar">
      <div className="wrap topbar-inner">
        <div className="brand"><span className="brand-icon"><Activity size={21} /></span>{productName}</div>
        <nav aria-label="Demo navigation">
          {role === "admin" ? <Link href="/admin" className="nav-active" aria-current="page"><LayoutDashboard size={16} /> Admin</Link>
            : <Link href="/admin" className="back"><ArrowLeft size={16} /> Back to Admin <span>(demo)</span></Link>}
        </nav>
        <span className="pill role"><span className="dot" />{roleName} view</span>
      </div>
    </header>
    <div className="wrap">
      <aside className="notice"><ShieldCheck size={18} /><span><strong>Research prototype.</strong> Synthetic data only. Clinician review required. Demo roles simulate access.</span></aside>
      <main>
        {role === "admin" ? <Admin /> : loaded ? <>
          <div className="page-title">
            <div className="eyebrow">{role === "patient" ? "Your hospital stay" : "Inpatient diabetes · synthetic case"}</div>
            <h1>{role === "doctor" ? "Admission review" : role === "nurse" ? "Bedside monitoring" : "Your blood sugar"}</h1>
            <p>{role === "doctor" ? "Review admission inputs, assess hypoglycemia risk, and prepare a medication review."
              : role === "nurse" ? "Review the case and record observations from this stay."
              : "See your blood sugar checks and learn what the example risk number means."}</p>
          </div>
          {role === "doctor" ? <Doctor /> : role === "nurse" ? <Nurse /> : <PatientView />}
        </> : <section className="card empty"><h1>No case loaded</h1><p>Load the synthetic case to open the {role} workspace.</p><button className="primary" onClick={() => loadDemo(true)}>Load Mrs. Gupta’s case</button></section>}
      </main>
      <footer><Activity size={15} /> {productName} <span>·</span> Inpatient diabetes demo</footer>
    </div>
  </div>;
}

function Admin() {
  const { loaded, loadDemo } = useDemo();
  return <>
    <div className="page-title">
      <div className="eyebrow">Inpatient diabetes · demo control</div>
      <h1>Demo workspace</h1>
      <p>Follow one admission through the doctor, nurse, and patient views.</p>
    </div>
    <section className="case-banner">
      <div className="case-person"><div className="avatar">GG</div><div>
        <span className="eyebrow">Organizer’s synthetic case</span>
        <h2>{patient.name}</h2>
        <p>{patient.age} years · {patient.diagnosis}</p>
      </div></div>
      <div className="case-controls">
        <span className="pill" role="status">{loaded ? "Case loaded" : "Ready to load"}</span>
        {loaded ? <button className="secondary" onClick={() => loadDemo(true)}>Reset demo</button>
          : <button className="primary" onClick={() => loadDemo(true)}>Load demo case</button>}
      </div>
    </section>
    <h2 className="section-title">Choose a view</h2>
    <div className="role-grid">{roles.map(({ name, path, icon: Icon, detail }) =>
      <Link className="card role-card" href={path} key={name} onClick={() => { if (!loaded) loadDemo(true); }}>
        <span className="tile-icon"><Icon size={23} /></span>
        <h3>{name}</h3><p>{detail}</p>
        <span className="role-action">View as {name} <ArrowRight size={17} /></span>
      </Link>
    )}</div>
  </>;
}
