import { ReactNode } from "react";

type Props = {
  title: string;
  description?: string;
  actions?: ReactNode;
  children: ReactNode;
};

export function SettingsCard({ title, description, actions, children }: Props) {
  return (
    <article className="settings-card">
      <div className="settings-card-header">
        <div>
          <h3>{title}</h3>
          {description ? <p className="settings-card-desc">{description}</p> : null}
        </div>
        {actions ? <div className="settings-card-actions">{actions}</div> : null}
      </div>
      <div className="settings-card-body">{children}</div>
    </article>
  );
}
