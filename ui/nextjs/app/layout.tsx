import type { Metadata } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";
import { Penyedia } from "@/components/Penyedia";
import { Shell } from "@/components/Shell";

// Font utama seluruh UI: Plus Jakarta Sans (di-host sendiri oleh next/font, tanpa request ke Google saat dibuka).
const jakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800"],
  style: ["normal", "italic"],
  variable: "--font-jakarta",
  display: "swap",
});

export const metadata: Metadata = {
  title: "CekJabat – Cek Fakta Jabatan Publik",
  description: "Cek fakta temporal jabatan publik Indonesia dari korpus Wikipedia bahasa Indonesia yang dibekukan.",
};

// Dijalankan sebelum halaman digambar: pasang tema & keadaan sidebar tersimpan supaya tidak berkedip.
const SKRIP_AWAL = `(function(){try{var d=document.documentElement;
d.setAttribute("data-tema",localStorage.getItem("cekjabat_tema")||(matchMedia("(prefers-color-scheme: dark)").matches?"gelap":"terang"));
d.setAttribute("data-sidebar",localStorage.getItem("cekjabat_sidebar")||"lebar");}catch(e){}})()`;

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="id" className={jakarta.variable} data-tema="terang" data-sidebar="lebar" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: SKRIP_AWAL }} />
      </head>
      <body>
        <Penyedia>
          <Shell>{children}</Shell>
        </Penyedia>
      </body>
    </html>
  );
}
