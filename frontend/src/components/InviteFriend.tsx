import { Button, useToast } from "./ui";

/** Копіює посилання на реєстрацію. */
export function InviteFriend() {
  const toast = useToast();
  const invite = async () => {
    const link = `${window.location.origin}/register`;
    try {
      await navigator.clipboard.writeText(link);
    } catch {
      return toast(`Надішліть другу посилання: ${link}`);
    }
    const local = ["127.0.0.1", "localhost"].includes(window.location.hostname);
    toast(local ? "Посилання скопійовано, але воно відкриється лише на цьому комп'ютері" : "Посилання для друга скопійовано");
  };
  return <Button size="sm" onClick={() => void invite()}>Запросити друга</Button>;
}
