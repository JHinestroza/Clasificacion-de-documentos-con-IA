import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import { useAuth } from "../auth";
import { errorMessage } from "../api/client";
import type { Fonds } from "../api/models";
import type { SeriesRevision } from "../api/archival";
import { useResource } from "../hooks/useResource";
import { Alert, Busy, Modal, Pagination, date } from "../components/common";

function SeriesHistory({ id }: { id: string }) {
    const { api } = useAuth();
    const [offset, setOffset] = useState(0);
    const rows = useResource(
        useCallback(
            (signal) => api.archival.seriesHistory(id, offset, signal),
            [api, id, offset],
        ),
    );
    return (
        <section aria-label="Historial de la serie">
            <h3>Historial de la serie</h3>
            {rows.loading ? (
                <Busy />
            ) : rows.error ? (
                <Alert>{rows.error}</Alert>
            ) : (
                <>
                    <ol className="archival-history">
                        {rows.data?.map((row) => (
                            <li key={row.revision}>
                                <strong>
                                    Versión {row.revision} · {row.name}
                                </strong>
                                <p>
                                    {row.active ? "Activa" : "Inactiva"} ·{" "}
                                    {date(row.created_at)}
                                </p>
                                <p>{row.reason}</p>
                                <p className="muted">
                                    Responsable: {row.actor_id}
                                </p>
                            </li>
                        ))}
                    </ol>
                    {rows.data?.length === 0 && (
                        <p>No hay revisiones disponibles.</p>
                    )}
                    <Pagination
                        offset={offset}
                        count={rows.data?.length ?? 0}
                        onChange={setOffset}
                    />
                </>
            )}
        </section>
    );
}
function SeriesForm({
    fonds,
    current,
    done,
    cancel,
}: {
    fonds: Fonds;
    current: SeriesRevision | null;
    done: () => void;
    cancel: () => void;
}) {
    const { api } = useAuth();
    const [name, setName] = useState(current?.name ?? "");
    const [active, setActive] = useState(current?.active ?? true);
    const [reason, setReason] = useState("");
    const [busy, setBusy] = useState(false),
        [error, setError] = useState("");
    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        setBusy(true);
        setError("");
        try {
            if (current)
                await api.archival.reviseSeries(
                    current.id,
                    current.revision,
                    name,
                    active,
                    reason,
                );
            else await api.archival.createSeries(fonds.id, name, reason);
            done();
        } catch (failure) {
            setError(errorMessage(failure));
        } finally {
            setBusy(false);
        }
    }
    return (
        <form
            className="intake-form archival-form"
            onSubmit={(event) => void submit(event)}
        >
            <h3>{current ? "Editar serie" : "Nueva serie"}</h3>
            {error && (
                <Alert>
                    {error} El formulario conserva tus datos. Cancela la edición
                    y actualiza el catálogo antes de volver a intentarlo si
                    cambió la versión.
                </Alert>
            )}
            <fieldset disabled={busy}>
                <label htmlFor="series-name">Nombre de la serie</label>
                <input
                    id="series-name"
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                    required
                    maxLength={200}
                />
                {current && (
                    <label className="checkbox-label">
                        <input
                            type="checkbox"
                            checked={active}
                            onChange={(event) =>
                                setActive(event.target.checked)
                            }
                        />
                        Serie activa
                    </label>
                )}
                <label htmlFor="series-reason">Motivo de esta versión</label>
                <textarea
                    id="series-reason"
                    value={reason}
                    onChange={(event) => setReason(event.target.value)}
                    required
                    minLength={3}
                    maxLength={500}
                />
            </fieldset>
            <div className="form-actions">
                <button
                    type="button"
                    className="button"
                    disabled={busy}
                    onClick={cancel}
                >
                    Cancelar edición
                </button>
                <button className="button primary" disabled={busy}>
                    {busy
                        ? "Guardando…"
                        : current
                          ? "Guardar versión de serie"
                          : "Crear serie"}
                </button>
            </div>
        </form>
    );
}
export function SeriesCatalog({
    fonds,
    close,
}: {
    fonds: Fonds;
    close: () => void;
}) {
    const { api, user } = useAuth();
    const [offset, setOffset] = useState(0);
    const [editing, setEditing] = useState<SeriesRevision | "new" | null>(null);
    const [history, setHistory] = useState("");
    const [notice, setNotice] = useState("");
    const rows = useResource(
        useCallback(
            (signal) => api.archival.series(fonds.id, offset, signal),
            [api, fonds.id, offset],
        ),
    );
    return (
        <Modal title={"Series de " + fonds.name} onClose={close}>
            <p>
                Las series pertenecen al fondo seleccionado. Sus cambios
                conservan el historial.
            </p>
            {notice && <Alert success>{notice}</Alert>}
            <div className="archival-toolbar">
                <button
                    className="button"
                    disabled={!!editing}
                    onClick={() => {
                        setHistory("");
                        rows.refresh();
                    }}
                >
                    Actualizar catálogo
                </button>
                {user?.is_superuser && !editing && (
                    <button
                        className="button primary"
                        onClick={() => {
                            setEditing("new");
                            setHistory("");
                            setNotice("");
                        }}
                    >
                        Nueva serie
                    </button>
                )}
            </div>
            {editing && user?.is_superuser ? (
                <SeriesForm
                    key={
                        editing === "new"
                            ? "new"
                            : editing.id + ":" + editing.revision
                    }
                    fonds={fonds}
                    current={editing === "new" ? null : editing}
                    cancel={() => setEditing(null)}
                    done={() => {
                        setEditing(null);
                        setNotice("La versión de la serie quedó guardada.");
                        rows.refresh();
                    }}
                />
            ) : rows.loading ? (
                <Busy />
            ) : rows.error ? (
                <Alert>{rows.error}</Alert>
            ) : (
                <>
                    <ul className="archival-list">
                        {rows.data?.map((row) => (
                            <li key={row.id}>
                                <div>
                                    <strong>{row.name}</strong>
                                    <p className="muted archival-reference">
                                        Ref. {row.id}
                                    </p>
                                    <p className="muted">
                                        Versión {row.revision} ·{" "}
                                        {row.active ? "Activa" : "Inactiva"}
                                    </p>
                                </div>
                                <div className="archival-toolbar">
                                    <button
                                        className="button"
                                        onClick={() =>
                                            setHistory(
                                                history === row.id
                                                    ? ""
                                                    : row.id,
                                            )
                                        }
                                        aria-label={
                                            "Historial de " +
                                            row.name +
                                            " · Ref. " +
                                            row.id
                                        }
                                    >
                                        Historial
                                    </button>
                                    {user?.is_superuser && (
                                        <button
                                            className="button"
                                            onClick={() => {
                                                setEditing(row);
                                                setHistory("");
                                                setNotice("");
                                            }}
                                            aria-label={
                                                "Editar serie " +
                                                row.name +
                                                " · Ref. " +
                                                row.id
                                            }
                                        >
                                            Editar
                                        </button>
                                    )}
                                </div>
                            </li>
                        ))}
                    </ul>
                    {rows.data?.length === 0 && (
                        <p className="empty-state">
                            Este fondo todavía no tiene series registradas.
                        </p>
                    )}
                    <Pagination
                        offset={offset}
                        count={rows.data?.length ?? 0}
                        onChange={(value) => {
                            setOffset(value);
                            setHistory("");
                        }}
                    />
                    {history && <SeriesHistory key={history} id={history} />}
                </>
            )}
        </Modal>
    );
}
