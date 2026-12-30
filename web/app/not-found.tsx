import Link from "next/link";

export default function NotFound() {
  return <div className="stack"><h1>This page doesn’t exist</h1><p className="lede">The link may be old. <Link href="/evidence/">All cases</Link> are listed on the evidence page.</p></div>;
}
