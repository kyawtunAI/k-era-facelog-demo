import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Link from "next/link";

import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "K-Era FaceLog Demo",
  description: "Face-recognition attendance demo with liveness check",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        {children}
        <footer className="mx-auto flex w-full max-w-6xl flex-wrap gap-x-4 gap-y-1 px-6 py-6 text-xs text-muted-foreground">
          <span>K-Era FaceLog · portfolio demo</span>
          <Link href="/privacy" className="hover:underline">
            Privacy
          </Link>
          <Link href="/attendance/remove" className="hover:underline">
            Remove my data
          </Link>
        </footer>
      </body>
    </html>
  );
}
