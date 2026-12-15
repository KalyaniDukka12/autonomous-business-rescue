import { Link } from "react-router-dom";
import { Compass } from "lucide-react";
import { Button } from "@/components/ui/button";

export default function NotFoundPage() {
  return (
    <div className="mx-auto mt-20 max-w-md text-center">
      <Compass className="mx-auto h-10 w-10 text-slate-400" />
      <h1 className="mt-4 text-xl font-semibold">Page not found</h1>
      <p className="mt-1 text-sm text-muted-foreground">The page you requested does not exist.</p>
      <Button asChild className="mt-6"><Link to="/">Back to overview</Link></Button>
    </div>
  );
}
