function Placeholder({ title, stage }: { title: string; stage: string }) {
  return (
    <>
      <h1 className="page-title">{title}</h1>
      <div className="panel">
        <p style={{ margin: 0, color: "var(--muted)" }}>
          This module is scheduled for {stage}. Stage 1 provides navigation shell and CRM foundation.
        </p>
      </div>
    </>
  );
}

export default function SequencesPage() {
  return <Placeholder title="Sequences" stage="Stage 5" />;
}
