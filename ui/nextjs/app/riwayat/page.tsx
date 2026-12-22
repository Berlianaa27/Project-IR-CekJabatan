import type { Metadata } from "next";
import { HalamanRiwayat } from "@/components/HalamanRiwayat";

export const metadata: Metadata = { title: "Riwayat · CekJabat" };

export default function Riwayat() {
  return <HalamanRiwayat />;
}
