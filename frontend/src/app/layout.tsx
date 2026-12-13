import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";

// Poppins (SIL Open Font License, see fonts/Poppins-OFL.txt): Latin and Devanagari. Other Indian scripts fall back
// to the system's Noto / Nirmala UI fonts (tailwind.config.ts).
const poppins = localFont({
  src: [
    { path: "./fonts/Poppins-Regular.ttf", weight: "400", style: "normal" },
    { path: "./fonts/Poppins-Medium.ttf", weight: "500", style: "normal" },
    { path: "./fonts/Poppins-Bold.ttf", weight: "700", style: "normal" },
  ],
  variable: "--font-sans",
  display: "swap",
});

// Read API_URL at request time (not build time) so one image works on any host.
export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "PoliceAssistant — Complaint Drafting Assistant",
  description: "Officer-operated assistant for writing down citizen complaints",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const runtimeApi = process.env.API_URL || "";
  return (
    <html lang="en" className={poppins.variable} suppressHydrationWarning>
      <body suppressHydrationWarning>
        {runtimeApi ? (
          <script dangerouslySetInnerHTML={{ __html: `window.__POLICEASSISTANT_API_URL__=${JSON.stringify(runtimeApi)};` }} />
        ) : null}
        {children}
      </body>
    </html>
  );
}
