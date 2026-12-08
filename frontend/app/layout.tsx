import type { Metadata } from "next";
import Script from "next/script";

import { THEME_STORAGE_KEY } from "@/lib/theme";

import "./globals.css";

export const metadata: Metadata = {
  title: "ScholarCopilot — Find your next opportunity",
  description:
    "A team of AI agents searches, verifies, and matches scholarships to your academic profile.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <Script id="theme-preference" strategy="beforeInteractive">
          {`const theme=localStorage.getItem(${JSON.stringify(THEME_STORAGE_KEY)});if(theme==="dark"||theme==="light")document.documentElement.dataset.theme=theme;`}
        </Script>
      </head>
      <body>{children}</body>
    </html>
  );
}
