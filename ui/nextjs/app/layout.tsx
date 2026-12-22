import type { Metadata } from "next";
import "./globals.css";
import { Penyedia } from "@/components/Penyedia";
import { Shell } from "@/components/Shell";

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
    <html lang="id" data-tema="terang" data-sidebar="lebar" suppressHydrationWarning>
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
