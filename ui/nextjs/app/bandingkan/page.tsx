import type { Metadata } from "next";
import { HalamanBandingkan } from "@/components/HalamanBandingkan";

export const metadata: Metadata = { title: "Bandingkan sistem · CekJabat" };

export default function Bandingkan() {
  return <HalamanBandingkan />;
}
