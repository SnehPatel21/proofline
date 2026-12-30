/** The public site is static and has no server. The Docker image serves these pages next to the API and sets "same-origin". */
const setting = process.env.NEXT_PUBLIC_API;
export const hasApi = Boolean(setting);
const root = setting === "same-origin" ? "" : (setting ?? "");

export async function post<T>(path: string, body: unknown): Promise<T> {
  const raw = body instanceof Blob;
  const reply = await fetch(`${root}${path}`, { method: "POST", headers: raw ? {} : { "content-type": "application/json" }, body: raw ? body : JSON.stringify(body) });
  const data = await reply.json().catch(() => ({}));
  if (!reply.ok) throw new Error(typeof data.detail === "string" ? data.detail : `The server answered with ${reply.status}.`);
  return data as T;
}
