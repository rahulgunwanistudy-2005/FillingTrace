import Link from "next/link";

export default function NotFound() {
  return (
    <div className="state">
      <h1 className="page-h">Page not found</h1>
      <p>
        This review has four views. Start at the <Link href="/">review brief</Link>.
      </p>
    </div>
  );
}
