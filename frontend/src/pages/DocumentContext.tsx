import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import { useAuth } from "../auth";
import { errorMessage } from "../api/client";
import type {
    ContextInput,
    DocumentContext as Context,
    SeriesRevision,
} from "../api/archival";
import { useResource } from "../hooks/useResource";
import { Alert, Busy, Pagination, date } from "../components/common";

function ContextValues({ value }: { value: Context }) {
    return (
        <dl className="metadata-values archival-values">
            <div>
                <dt>Serie</dt>
                <dd>
                    {value.series_name ?? "Sin asignar"}
                    {value.series_id && (
                        <span className="metadata-evidence archival-reference">
                            Ref. {value.series_id}
                        </span>
                    )}
                    {value.series_revision !== null && (
                        <span className="metadata-evidence">
                            Versión de serie registrada: {value.series_revision}
                        </span>
                    )}
                    {value.series_current_name !== null &&
                        value.series_current_name !== value.series_name && (
                            <span className="metadata-evidence">
                                Nombre actual: {value.series_current_name}
                            </span>
                        )}
                    {value.series_active === false && (
                        <span className="metadata-evidence">
                            Serie actualmente inactiva
                        </span>
                    )}
                </dd>
            </div>
            <div>
                <dt>Caja</dt>
                <dd>{value.box_number ?? "—"}</dd>
            </div>
            <div>
                <dt>No. Carpeta</dt>
                <dd>{value.folder_number ?? "—"}</dd>
            </div>
            <div>
                <dt>Nombre de carpeta</dt>
                <dd>{value.folder_name ?? "—"}</dd>
            </div>
            <div>
                <dt>No. Documento</dt>
                <dd>{value.document_number ?? "—"}</dd>
            </div>
        </dl>
    );
}
function ContextHistory({ id }: { id: string }) {
    const { api } = useAuth();
    const [offset, setOffset] = useState(0);
    const rows = useResource(
        useCallback(
            (signal) => api.archival.contextHistory(id, offset, signal),
            [api, id, offset],
        ),
    );
    return (
        <section aria-label="Historial del contexto">
            <h4>Historial del contexto</h4>
            {rows.loading ? (
                <Busy />
            ) : rows.error ? (
                <Alert>{rows.error}</Alert>
            ) : (
                <>
                    <ol className="archival-history">
                        {rows.data?.map((row) => (
                            <li key={row.revision}>
                                <strong>Revisión {row.revision}</strong>
                                <p>
                                    {row.created_at
                                        ? date(row.created_at)
                                        : "—"}{" "}
                                    · {row.reason}
                                </p>
                                <p className="muted">
                                    Responsable: {row.actor_id ?? "—"}
                                </p>
                                <ContextValues value={row} />
                            </li>
                        ))}
                    </ol>
                    {rows.data?.length === 0 && (
                        <p>No hay correcciones administrativas registradas.</p>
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
function ContextForm({
    current,
    done,
    cancel,
}: {
    current: Context;
    done: () => void;
    cancel: () => void;
}) {
    const { api } = useAuth();
    const [series, setSeries] = useState(current.series_id ?? "");
    const [box, setBox] = useState(current.box_number ?? ""),
        [folder, setFolder] = useState(current.folder_number ?? "");
    const [folderName, setFolderName] = useState(current.folder_name ?? ""),
        [documentNumber, setDocumentNumber] = useState(
            current.document_number ?? "",
        );
    const [reason, setReason] = useState("");
    const [offset, setOffset] = useState(0),
        [previousChoices, setPreviousChoices] = useState<SeriesRevision[]>([]);
    const [busy, setBusy] = useState(false),
        [error, setError] = useState("");
    const choices = useResource(
        useCallback(
            (signal) => api.archival.series(current.fonds_id, offset, signal),
            [api, current.fonds_id, offset],
        ),
    );
    const allChoices = Array.from(
        new Map(
            [...previousChoices, ...(choices.data ?? [])].map((row) => [
                row.id,
                row,
            ]),
        ).values(),
    );
    const hasCurrent = allChoices.some((row) => row.id === current.series_id);
    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        setBusy(true);
        setError("");
        const input: ContextInput = {
            expected_revision: current.revision,
            series_id: series || null,
            box_number: box === "" ? null : box,
            folder_number: folder === "" ? null : folder,
            folder_name: folderName === "" ? null : folderName,
            document_number: documentNumber === "" ? null : documentNumber,
            reason,
        };
        try {
            await api.archival.saveContext(current.document_id, input);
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
            <h4>Corregir contexto</h4>
            <p className="field-help">
                Los datos vacíos quedarán sin asignar. La corrección conserva
                las revisiones anteriores.
            </p>
            {error && (
                <Alert>
                    {error} Tus datos siguen en el formulario. Puedes cancelar y
                    actualizar el contexto para consultar su versión vigente.
                </Alert>
            )}
            <fieldset disabled={busy}>
                <label htmlFor="context-series">Serie del documento</label>
                <select
                    id="context-series"
                    value={series}
                    onChange={(event) => setSeries(event.target.value)}
                >
                    <option value="">Sin asignar</option>
                    {!hasCurrent && current.series_id && (
                        <option value={current.series_id}>
                            {current.series_current_name ??
                                current.series_name ??
                                "Serie asignada"}{" "}
                            · asignada · Ref. {current.series_id}
                        </option>
                    )}
                    {allChoices.map((row) => (
                        <option
                            key={row.id}
                            value={row.id}
                            disabled={
                                !row.active && row.id !== current.series_id
                            }
                        >
                            {row.name} · Ref. {row.id}
                            {row.active ? "" : " · inactiva"}
                        </option>
                    ))}
                </select>
                <p className="field-help archival-reference">
                    Referencia seleccionada: {series || "Sin asignar"}
                </p>
                {choices.loading && <Busy label="Consultando series…" />}
                {choices.error && <Alert>{choices.error}</Alert>}
                {!choices.loading &&
                    !choices.error &&
                    choices.data?.length === 20 && (
                        <button
                            type="button"
                            className="button"
                            onClick={() => {
                                setPreviousChoices(allChoices);
                                setOffset(offset + 20);
                            }}
                        >
                            Cargar más series
                        </button>
                    )}
                <label htmlFor="context-box">Caja</label>
                <input
                    id="context-box"
                    value={box}
                    maxLength={100}
                    onChange={(event) => setBox(event.target.value)}
                />
                <label htmlFor="context-folder">No. Carpeta</label>
                <input
                    id="context-folder"
                    value={folder}
                    maxLength={100}
                    onChange={(event) => setFolder(event.target.value)}
                />
                <label htmlFor="context-folder-name">Nombre de carpeta</label>
                <input
                    id="context-folder-name"
                    value={folderName}
                    maxLength={255}
                    onChange={(event) => setFolderName(event.target.value)}
                />
                <label htmlFor="context-number">No. Documento</label>
                <input
                    id="context-number"
                    aria-describedby="context-number-help"
                    value={documentNumber}
                    maxLength={100}
                    onChange={(event) => setDocumentNumber(event.target.value)}
                />
                <p id="context-number-help" className="field-help">
                    Este dato administrativo adicional no modifica el código
                    archivístico. Déjalo vacío si el inventario no lo confirma.
                </p>
                <label htmlFor="context-reason">Motivo de la corrección</label>
                <textarea
                    id="context-reason"
                    value={reason}
                    required
                    minLength={3}
                    maxLength={500}
                    onChange={(event) => setReason(event.target.value)}
                />
            </fieldset>
            <div className="form-actions">
                <button
                    type="button"
                    className="button"
                    onClick={cancel}
                    disabled={busy}
                >
                    Cancelar corrección
                </button>
                <button className="button primary" disabled={busy}>
                    {busy ? "Guardando…" : "Guardar contexto"}
                </button>
            </div>
        </form>
    );
}
function LoadedContext({ id }: { id: string }) {
    const { api, user } = useAuth();
    const [editing, setEditing] = useState(false),
        [history, setHistory] = useState(false),
        [notice, setNotice] = useState("");
    const current = useResource(
        useCallback((signal) => api.archival.context(id, signal), [api, id]),
    );
    if (current.loading) return <Busy />;
    if (current.error)
        return (
            <>
                <Alert>{current.error}</Alert>
                <button className="button" onClick={current.refresh}>
                    Volver a consultar contexto
                </button>
            </>
        );
    if (!current.data) return null;
    return (
        <>
            {notice && <Alert success>{notice}</Alert>}
            {editing && user?.is_superuser ? (
                <ContextForm
                    current={current.data}
                    cancel={() => setEditing(false)}
                    done={() => {
                        setEditing(false);
                        setHistory(false);
                        setNotice(
                            "La corrección administrativa quedó guardada.",
                        );
                        current.refresh();
                    }}
                />
            ) : (
                <>
                    <p className="muted">
                        {current.data.revision === 0
                            ? "Sin contexto administrativo registrado."
                            : "Revisión administrativa " +
                              current.data.revision}
                    </p>
                    <ContextValues value={current.data} />
                    {current.data.reason && (
                        <p>Motivo: {current.data.reason}</p>
                    )}
                    <div className="archival-toolbar">
                        <button
                            className="button"
                            onClick={() => {
                                setNotice("");
                                current.refresh();
                            }}
                        >
                            Actualizar contexto
                        </button>
                        <button
                            className="button"
                            onClick={() => setHistory(!history)}
                        >
                            {history
                                ? "Ocultar historial del contexto"
                                : "Ver historial del contexto"}
                        </button>
                        {user?.is_superuser && (
                            <button
                                className="button"
                                onClick={() => {
                                    setEditing(true);
                                    setHistory(false);
                                    setNotice("");
                                }}
                            >
                                Corregir contexto
                            </button>
                        )}
                    </div>
                    {history && (
                        <ContextHistory key={current.data.revision} id={id} />
                    )}
                </>
            )}
        </>
    );
}
export function DocumentContext({ id }: { id: string }) {
    const [open, setOpen] = useState(false);
    return (
        <section
            className="archival-context"
            aria-label="Contexto administrativo"
        >
            <h3>Contexto administrativo</h3>
            <button
                className="button"
                aria-expanded={open}
                onClick={() => setOpen(!open)}
            >
                {open ? "Ocultar contexto" : "Consultar contexto"}
            </button>
            {open && <LoadedContext id={id} />}
        </section>
    );
}
