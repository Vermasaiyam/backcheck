export const rupees = (paise: number) => `₹${Math.round(paise / 100).toLocaleString("en-IN")}`;
export const percent = (share: number) => `${Math.round(share * 100)}%`;
export const label = (text: string) => text.charAt(0).toUpperCase() + text.slice(1).replaceAll("_", " ");
export const day = (iso: string) =>
  new Date(iso.replace(" ", "T") + "Z").toLocaleDateString("en-GB", {
    day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
  });
export const agentName = (model: string) => {
  if (model === "rules") return "Simple rules, no AI";
  if (model === "policy") return "Full policy rules, no AI";
  const words = model.split("-").map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");
  return words.replace(/(\d) (\d)\b/, "$1.$2");
};
