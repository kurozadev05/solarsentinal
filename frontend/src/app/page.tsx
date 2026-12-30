import { AI_DAY } from "@/features/solar-simulator/lib/load-day";
import { SolarSimulator } from "@/features/solar-simulator/solar-simulator";
import { utcDay } from "@/lib/format";

/** The day comes from the address (/?day=2024-05-10), so that it can be linked and shared. */
export default async function Home({ searchParams }: PageProps<"/">) {
  const { day } = await searchParams;
  const today = utcDay(new Date());
  const wanted = typeof day === "string" && /^\d{4}-\d{2}-\d{2}$/.test(day) && !isNaN(Date.parse(day)) ? day : AI_DAY;
  const shown = wanted <= today ? wanted : today;
  return <SolarSimulator key={shown} day={shown} today={today} />;
}
