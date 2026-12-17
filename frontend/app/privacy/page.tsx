import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Privacy · K-Era FaceLog Demo",
  description: "What this demo stores about you, why, and for how long.",
};

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-lg font-semibold">{title}</h2>
      <div className="flex flex-col gap-2 text-sm leading-relaxed text-muted-foreground [&_b]:text-foreground">
        {children}
      </div>
    </section>
  );
}

export default function PrivacyPage() {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-8 px-6 py-16">
      <header className="flex flex-col gap-2">
        <Link
          href="/"
          className="text-sm text-muted-foreground hover:underline"
        >
          ← K-Era FaceLog
        </Link>
        <h1 className="text-3xl font-semibold tracking-tight">Privacy</h1>
        <p className="text-muted-foreground">
          K-Era FaceLog is a <b className="text-foreground">portfolio demo</b>,
          not a real company&apos;s attendance system. It keeps as little as it
          can, for as short as it can.
        </p>
      </header>

      <Section title="What is stored when you register">
        <ul className="list-disc pl-5">
          <li>
            <b>A face vector:</b> 128 numbers that describe your face, made by
            the face model. It can&apos;t be turned back into a photo.
          </li>
          <li>
            <b>A small face thumbnail</b> (160×160 pixels), so the owner
            dashboard can show who checked in. It sits in private storage; the
            dashboard gets a link that expires after an hour.
          </li>
          <li>
            <b>What you type:</b> name, department, and optionally position and
            phone number.
          </li>
          <li>
            <b>Your check-ins:</b> the time of each day&apos;s first scan, and
            whether it was on time or late.
          </li>
        </ul>
        <p>
          The <b>liveness video is never stored or uploaded</b>. Your browser
          checks the blink and head turns itself and sends only a few still
          frames, which the server uses to make the face vector and then throws
          away.
        </p>
      </Section>

      <Section title="How long it is kept">
        <p>
          <b>
            Everything about you is deleted automatically 7 days after you
            register.
          </b>{" "}
          A cleanup runs every night at 03:00 Thailand time. You can also delete
          it yourself at any time with{" "}
          <Link href="/attendance/remove" className="underline">
            Remove my data
          </Link>
          : you scan your face, confirm, and your vector, thumbnail, details and
          check-ins are deleted at once.
        </p>
      </Section>

      <Section title="Who can see what">
        <ul className="list-disc pl-5">
          <li>
            <b>Anyone</b> can see the public attendance list: names,
            departments, check-in times and status. No photos, no phone numbers.
          </li>
          <li>
            <b>The owner</b> (signed in) also sees thumbnails and phone numbers,
            and can remove people.
          </li>
          <li>
            <b>Demo viewers</b> (&ldquo;Try owner view&rdquo;) see thumbnails
            but not phone numbers, and can&apos;t remove anyone.
          </li>
        </ul>
      </Section>

      <Section title="The AI assistant">
        <p>
          The owner view has an AI assistant that answers questions about
          attendance. It reads only names, departments, positions and check-in
          times, through fixed read-only tools. It{" "}
          <b>never sees faces, thumbnails, face vectors or phone numbers</b>,
          and it can&apos;t change anything. Questions and those attendance
          facts are sent to the AI provider (Groq) to write the answer.
        </p>
      </Section>

      <Section title="Services used">
        <ul className="list-disc pl-5">
          <li>
            <b>Supabase</b> (database and private file storage, Singapore
            region).
          </li>
          <li>
            <b>Vercel</b> (hosts the website and the API).
          </li>
          <li>
            <b>Groq</b> (the AI model, owner view only).
          </li>
        </ul>
        <p>
          To stop abuse, the API counts requests per network. It stores a salted
          hash of your IP address, never the address itself, and deletes the
          counts after a day. There are no analytics or advertising trackers.
        </p>
      </Section>

      <Section title="The sample company">
        <p>
          The &ldquo;Golden Lotus Trading&rdquo; employees marked <b>Sample</b>{" "}
          are made up. They have no faces and no real data; they exist so the
          demo never looks empty.
        </p>
      </Section>

      <p className="text-xs text-muted-foreground">
        Please only register your own face, and don&apos;t enter information you
        wouldn&apos;t want a stranger to see for a week.
      </p>
    </main>
  );
}
