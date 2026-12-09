import type { Metadata, Viewport } from "next"
import { Georama } from "next/font/google"
import { Suspense } from "react"

import { AppShell } from "@/components/app-shell"
import "./globals.css"

const georama = Georama({ subsets: ["latin"], variable: "--font-georama", display: "swap" })

export const metadata: Metadata = {
  title: "Innovexa",
  description: "Turn ideas into measurable impact",
}

export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#0B1F3B" }

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${georama.variable} h-full antialiased`}>
      <body className="min-h-full">
        <Suspense fallback={null}>
          <AppShell>{children}</AppShell>
        </Suspense>
      </body>
    </html>
  )
}
