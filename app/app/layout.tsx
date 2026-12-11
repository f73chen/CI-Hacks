import { readFileSync } from "node:fs";
import path from "node:path";
import type { Metadata } from "next";
import { IBM_Plex_Sans } from "next/font/google";
import { DemoProvider } from "../components/demo-state";
import { productName } from "../lib/fixture";
import "./globals.css";

export const metadata: Metadata = { title: productName, description: "Clinical workspace for inpatient diabetes care research" };
// The typeface of the team's Claude design. Next downloads it once and serves it locally.
const plex = IBM_Plex_Sans({ subsets: ["latin"], weight: ["400", "500", "600", "700"], variable: "--font-plex", display: "swap" });

export default function Layout({ children }: { children: React.ReactNode }) {
  // One copy of the organizer's note: the fixture that extract_note() has a saved result for.
  const guptaNote = readFileSync(path.join(process.cwd(), "doctor_backend", "fixtures", "gupta_note.txt"), "utf8");
  return <html lang="en" className={plex.variable}><body><DemoProvider guptaNote={guptaNote}>{children}</DemoProvider></body></html>;
}
