import { Link } from "react-router-dom";
import { Disc3 } from "lucide-react";
import { Button } from "@/components/ui";

export default function NotFound() {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center py-20 text-center">
      <Disc3 size={44} className="text-ink-3" aria-hidden="true" />
      <h1 className="mt-5 text-3xl font-semibold">Ця сторінка не грає</h1>
      <p className="mt-2 text-ink-2">Можливо, посилання застаріло або альбом ще не додано до каталогу. Спробуйте знайти його через пошук.</p>
      <div className="mt-6 flex gap-2">
        <Link to="/search"><Button variant="primary">До пошуку</Button></Link>
        <Link to="/"><Button>На головну</Button></Link>
      </div>
    </div>
  );
}
