import type { Metadata } from "next";
import { Playfair_Display, Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";

const playfairDisplay = Playfair_Display({
  variable: "--font-serif",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800", "900"],
  style: ["normal", "italic"],
});

const plusJakartaSans = Plus_Jakarta_Sans({
  variable: "--font-sans",
  subsets: ["latin"],
  weight: ["300", "400", "500", "600", "700", "800"],
});

export const metadata: Metadata = {
  title: "Brew & Bloom Café — AI Marketing Workspace",
  description: "Exclusive Creative Intelligence and campaign engine for Pune's premium sanctuary.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${plusJakartaSans.variable} ${playfairDisplay.variable} h-full antialiased light`}
      style={{ scrollBehavior: "smooth" }}
    >
      <body className="h-full bg-[#FAF8F5] text-[#2C221C] font-sans antialiased overflow-x-hidden selection:bg-[#C5A880]/30 selection:text-[#1F1611]">
        {children}
      </body>
    </html>
  );
}
