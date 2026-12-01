import { useCallback, useState } from "react";
import { useAuth } from "../auth";
import { errorMessage } from "../api/client";
import type { SourcePreview, PreviewState } from "../api/sources";
import { useResource } from "../hooks/useResource";
import { Alert, Busy, date } from "../components/common";

const states: Record<PreviewState, string> = {
    ready: "Preparada",
    scanning: "En curso",
    paused: "En pausa",
    finished: "Finalizada",
    cancelled: "Cancelada",
    expired: "Caducada",
    interrupted: "Interrumpida",
};
const reasons: Record<string, string> = {
    result_expired: "Terminó el plazo para consultar este resultado.",
    execution_interrupted:
        "La ejecución se interrumpió y requiere una nueva preexploración.",
    metadata_quota: "Se alcanzó el límite de metadatos de la preexploración.",
    unsafe_entry: "Entrada excluida por seguridad.",
    resource_limit: "Se alcanzó el límite de este tramo.",
    step_limit: "Se alcanzó el límite de este tramo.",
    time_limit: "Se alcanzó el tiempo de este tramo.",
    entry_limit: "Se alcanzó el límite de entradas.",
    page_limit: "Quedan entradas para la página siguiente.",
    scan_limit: "Se alcanzó el límite de la preexploración.",
    metadata_limit: "Se alcanzó el límite de metadatos.",
    quota_exceeded: "Se alcanzó el límite de metadatos.",
    access_denied: "No se pudo acceder a una parte de la carpeta.",
    access_error: "No se pudo acceder a una parte de la carpeta.",
    unavailable: "La ubicación no está disponible.",
    source_unavailable: "La ubicación no está disponible.",
    source_changed: "Cambió la ubicación autorizada.",
    scope_changed: "Cambió el ámbito autorizado.",
    cancelled: "La preexploración fue cancelada.",
    expired: "Terminó el plazo para continuar la preexploración.",
    interrupted:
        "La preexploración se interrumpió y requiere una nueva ejecución.",
    symlink: "Enlace excluido.",
    reparse_point: "Enlace o punto de análisis excluido.",
    not_regular_file: "No es un archivo regular.",
    invalid_name: "Nombre no permitido.",
    depth_limit: "Se alcanzó el límite de profundidad.",
    root_changed: "Cambió la raíz autorizada.",
    cursor_expired: "El cursor caducó.",
};
export function sourceReason(reason: string | null): string {
    return reason
        ? (reasons[reason] ?? "No se pudo completar esta parte del recorrido.")
        : "Solo se muestran las entradas observadas.";
}
function Observations({ preview }: { preview: SourcePreview }) {
    const { api } = useAuth();
    const [cursor, setCursor] = useState<string | null>(null);
    const [previous, setPrevious] = useState<(string | null)[]>([]);
    const observations = useResource(
        useCallback(
            (signal) => api.sources.observations(preview.id, cursor, signal),
            [api, preview.id, cursor],
        ),
    );
    return (
        <section aria-label="Observaciones de la preexploración">
            <h4>Entradas observadas</h4>
            <button
                className="button"
                onClick={() => {
                    setCursor(null);
                    setPrevious([]);
                    observations.refresh();
                }}
            >
                Actualizar observaciones
            </button>
            {observations.loading ? (
                <Busy />
            ) : observations.error ? (
                <Alert>{observations.error}</Alert>
            ) : (
                observations.data && (
                    <>
                        <ul className="source-observations">
                            {observations.data.entries.map((entry, index) => (
                                <li
                                    key={
                                        JSON.stringify(entry.path_components) +
                                        index
                                    }
                                >
                                    <strong>{entry.name}</strong>
                                    <p className="source-relative">
                                        {entry.path_components.join(" / ")}
                                    </p>
                                    <p>
                                        {
                                            {
                                                directory: "Carpeta",
                                                pdf: "Nombre con extensión PDF",
                                                file: "Archivo",
                                                excluded: "Entrada excluida",
                                                error: "Error de acceso",
                                            }[entry.kind]
                                        }
                                        {" · "}
                                        {entry.size_bytes === null
                                            ? "Tamaño no observado"
                                            : entry.size_bytes +
                                              " bytes observados"}
                                    </p>
                                    {entry.reason && (
                                        <p>{sourceReason(entry.reason)}</p>
                                    )}
                                    <p>
                                        Candidato a código:{" "}
                                        {preview.code_check === "not_checked"
                                            ? "No comprobado"
                                            : (entry.code_candidate ??
                                              "No observado")}
                                        . Posible duplicado:{" "}
                                        {entry.potential_duplicate === null
                                            ? "No comprobado"
                                            : entry.potential_duplicate
                                              ? "Sí"
                                              : "No observado"}
                                        .
                                    </p>
                                </li>
                            ))}
                        </ul>
                        {!observations.data.entries.length && (
                            <p>No hay observaciones en esta página.</p>
                        )}
                        <div
                            className="archival-toolbar"
                            role="group"
                            aria-label="Páginas de observaciones"
                        >
                            <button
                                className="button"
                                disabled={!previous.length}
                                onClick={() => {
                                    setCursor(previous[previous.length - 1]);
                                    setPrevious(previous.slice(0, -1));
                                }}
                            >
                                Observaciones anteriores
                            </button>
                            <button
                                className="button"
                                disabled={!observations.data.next_cursor}
                                onClick={() => {
                                    setPrevious([...previous, cursor]);
                                    setCursor(observations.data!.next_cursor);
                                }}
                            >
                                Observaciones siguientes
                            </button>
                        </div>
                    </>
                )
            )}
        </section>
    );
}
export function SourcePreviewResults({
    preview,
    updatePreview,
}: {
    preview: SourcePreview;
    updatePreview: (value: SourcePreview | null) => void;
}) {
    const { api } = useAuth();
    const [busy, setBusy] = useState(false),
        [error, setError] = useState("");
    const canContinue =
        !!preview.next_cursor &&
        ["ready", "scanning", "paused"].includes(preview.state) &&
        !preview.scan_finished;
    const canCancel =
        ["ready", "scanning", "paused"].includes(preview.state) &&
        !preview.scan_finished;
    async function act(action: "refresh" | "continue" | "cancel") {
        setBusy(true);
        setError("");
        try {
            const result =
                action === "refresh"
                    ? await api.sources.preview(preview.id)
                    : action === "continue" && preview.next_cursor
                      ? await api.sources.continuePreview(
                            preview.id,
                            preview.next_cursor,
                        )
                      : await api.sources.cancelPreview(preview.id);
            updatePreview(result);
        } catch (failure) {
            setError(errorMessage(failure));
        } finally {
            setBusy(false);
        }
    }
    return (
        <section
            className="source-preview panel"
            aria-label="Resultado de preexploración"
        >
            <h3>Preexploración: {states[preview.state]}</h3>
            <p>
                Ámbito:{" "}
                <span className="archival-reference">{preview.scope_id}</span>.
                Carpeta:{" "}
                <span className="source-relative">
                    {preview.path_components.length
                        ? preview.path_components.join(" / ")
                        : "Raíz del ámbito"}
                </span>
                .
            </p>
            <p>Serie: {preview.series_id ?? "Sin asignar"}.</p>
            <p className="source-notice">
                Cobertura{" "}
                {preview.coverage === "partial"
                    ? "parcial"
                    : "completa del recorrido"}
                .{" "}
                {preview.stop_reason
                    ? sourceReason(preview.stop_reason)
                    : preview.scan_finished
                      ? "El recorrido terminó."
                      : "Quedan tramos por recorrer."}
            </p>
            <dl className="source-counts">
                <div>
                    <dt>Entradas con extensión PDF</dt>
                    <dd>{preview.pdf_named_entries}</dd>
                </div>
                <div>
                    <dt>Candidatos PDF regulares</dt>
                    <dd>{preview.regular_pdf_candidates}</dd>
                </div>
                <div>
                    <dt>Bytes conocidos</dt>
                    <dd>{preview.known_size_bytes}</dd>
                </div>
                <div>
                    <dt>Tamaños desconocidos</dt>
                    <dd>{preview.unknown_size_count}</dd>
                </div>
                <div>
                    <dt>Entradas excluidas</dt>
                    <dd>{preview.excluded_entries}</dd>
                </div>
                <div>
                    <dt>Errores de acceso</dt>
                    <dd>{preview.access_error_count}</dd>
                </div>
                <div>
                    <dt>Posibles códigos duplicados</dt>
                    <dd>
                        {preview.code_check === "not_checked" ||
                        preview.potential_duplicate_codes === null
                            ? "No comprobado"
                            : preview.potential_duplicate_codes}
                    </dd>
                </div>
            </dl>
            <p className="field-help">
                Estas cantidades corresponden solo a lo observado. La extensión
                no demuestra que un PDF sea válido. No se comprobaron hashes ni
                la estructura del PDF.
            </p>
            <p>
                Creada: {date(preview.created_at)} · Consulta hasta:{" "}
                {date(preview.expires_at)}
            </p>
            {["expired", "interrupted", "cancelled"].includes(
                preview.state,
            ) && (
                <p>
                    Esta ejecución no se puede continuar. Puedes consultar sus
                    observaciones y preparar una nueva.
                </p>
            )}
            {error && <Alert>{error}</Alert>}
            <div className="archival-toolbar">
                <button
                    className="button"
                    disabled={busy}
                    onClick={() => void act("refresh")}
                >
                    Actualizar preexploración
                </button>
                <button
                    className="button primary"
                    disabled={busy || !canContinue}
                    onClick={() => void act("continue")}
                >
                    Continuar tramo
                </button>
                <button
                    className="button"
                    disabled={busy || !canCancel}
                    onClick={() => void act("cancel")}
                >
                    Cancelar preexploración
                </button>
                {!canCancel && (
                    <button
                        className="button"
                        disabled={busy}
                        onClick={() => updatePreview(null)}
                    >
                        Preparar nueva preexploración
                    </button>
                )}
            </div>
            <Observations
                key={preview.id + preview.next_cursor + preview.state}
                preview={preview}
            />
        </section>
    );
}
