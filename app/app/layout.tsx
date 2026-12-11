import type { Metadata } from "next";
import { DemoProvider } from "../components/demo-state";
import { productName } from "../lib/fixture";
import "./globals.css";

export const metadata: Metadata = { title: productName, description: "Inpatient diabetes research prototype" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body><DemoProvider>{children}</DemoProvider></body></html>;
}
