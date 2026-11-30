import type { Metadata } from "next";
import "./globals.css";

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
    <html lang="en" suppressHydrationWarning>
      <body suppressHydrationWarning>
        {runtimeApi ? (
          <script dangerouslySetInnerHTML={{ __html: `window.__POLICEASSISTANT_API_URL__=${JSON.stringify(runtimeApi)};` }} />
        ) : null}
        {children}
      </body>
    </html>
  );
}
