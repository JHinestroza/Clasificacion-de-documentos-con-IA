import { useCallback, useState } from "react";
import { useAuth } from "../auth";
import { DocumentContext } from "./DocumentContext";
import { useResource } from "../hooks/useResource";
import type { MetadataValue } from "../api/processing";
import { Alert, Busy, Modal } from "../components/common";

export const processingStates: Record<string, string> = {
    pending_publish: "Pendiente de publicar",
    queued: "En cola",
    pending: "Pendiente",
    running: "Analizando",
    waiting: "Esperando reintento",
    finalizing: "Guardando resultado",
    succeeded: "Procesado",
    failed: "Fallido",
    blocked: "Requiere revisión",
};
export const processingReasons: Record<string, string> = {
    financial_approval_required:
        "Este intento requiere una autorización de consumo vigente para el PDF seleccionado.",
    provider_outcome_unknown:
        "No se pudo confirmar la respuesta del proveedor. Revisa el intento antes de reenviarlo.",
    provider_transient:
        "El proveedor no estuvo disponible tras los intentos permitidos.",
    provider_model:
        "El modelo configurado no está disponible para esta cuenta.",
    plan_changed:
        "Cambió la preparación del intento. Reprocesa para usar la nueva configuración.",
    internal_failure:
        "Ocurrió un error interno; el documento se conservó para revisión.",
    provider_auth:
        "El proveedor rechazó las credenciales. Solicita revisar la configuración.",
    provider_quota: "La cuenta del proveedor no dispone de cuota suficiente.",
    provider_refused: "El proveedor rechazó el análisis del documento.",
    provider_incomplete: "La respuesta no llegó completa.",
    invalid_metadata: "La respuesta no cumplió el esquema de metadatos.",
    missing_required_metadata:
        "No se encontraron todos los metadatos obligatorios.",
    profile_missing: "Falta un perfil activo para este fondo.",
    provider_input_limit:
        "El documento excede los límites de análisis configurados.",
    call_budget:
        "Se alcanzó el máximo de llamadas permitido para este intento.",
    access_revoked: "El operador ya no tiene el permiso o acceso requerido.",
    invalid_pdf: "El archivo no tiene una estructura PDF válida.",
    encrypted_pdf: "El PDF requiere contraseña.",
    changed: "El archivo cambió; se conservó para su revisión.",
    unsafe_path: "La ubicación no cumple las reglas de almacenamiento.",
    storage_unavailable: "No se pudo acceder al archivo.",
    move_conflict:
        "El destino del archivo requiere revisión; no se sobrescribió.",
    busy: "El archivo está ocupado por otra operación.",
    parser_limit:
        "Se alcanzó el límite de tiempo o memoria al preparar el PDF.",
    too_large: "El PDF supera el tamaño permitido.",
    invalid_code: "El nombre del archivo no contiene un código válido.",
};
export function cause(reason: string | null) {
    return reason
        ? (processingReasons[reason] ??
              "Consulta el historial para revisar el fallo.")
        : "—";
}
function display(value: MetadataValue) {
    return value === null ||
        value === "" ||
        (Array.isArray(value) && !value.length)
        ? "No consta"
        : Array.isArray(value)
          ? value.join(", ")
          : typeof value === "boolean"
            ? value
                ? "Sí"
                : "No"
            : String(value);
}
function Result({ document, job }: { document: string; job: string }) {
    const { api } = useAuth();
    const result = useResource(
        useCallback(
            (signal) => api.processing.result(document, job, signal),
            [api, document, job],
        ),
    );
    if (result.loading) return <Busy label="Cargando metadatos…" />;
    if (result.error) return <Alert>{result.error}</Alert>;
    const value = result.data?.result;
    if (!value)
        return (
            <p className="empty-state">
                Este intento no tiene metadatos completos publicados.
            </p>
        );
    return (
        <section aria-label="Metadatos del documento">
            <dl className="metadata-values">
                {Object.entries(value.fields).map(([key, field]) => (
                    <div key={key}>
                        <dt>
                            {result.data?.labels[key] ??
                                key.replaceAll("_", " ")}
                        </dt>
                        <dd>
                            {display(field.value)}
                            {field.pages.length > 0 && (
                                <span className="metadata-evidence">
                                    Páginas de origen: {field.pages.join(", ")}
                                </span>
                            )}
                        </dd>
                    </div>
                ))}
            </dl>
            {value.warnings.length > 0 && (
                <div className="metadata-notes">
                    <h3>Observaciones</h3>
                    <ul>
                        {value.warnings.map((warning, i) => (
                            <li key={i}>{warning}</li>
                        ))}
                    </ul>
                </div>
            )}
        </section>
    );
}
export function DocumentModal({
    id,
    close,
}: {
    id: string;
    close: () => void;
}) {
    const { api } = useAuth();
    const [selected, setSelected] = useState("");
    const detail = useResource(
        useCallback((signal) => api.processing.detail(id, signal), [api, id]),
    );
    const job = selected || detail.data?.attempts[0]?.job_id;
    return (
        <Modal title={detail.data?.code ?? "Documento"} onClose={close}>
            {detail.loading ? (
                <Busy />
            ) : detail.error ? (
                <Alert>{detail.error}</Alert>
            ) : (
                detail.data && (
                    <>
                        <p className="muted">
                            {detail.data.pages} páginas · Historial de
                            procesamiento
                        </p>
                        <DocumentContext key={id} id={id} />
                        <label className="metadata-attempt-choice">
                            Intento
                            <select
                                value={job ?? ""}
                                onChange={(e) => setSelected(e.target.value)}
                            >
                                {detail.data.attempts.map((a) => (
                                    <option key={a.job_id} value={a.job_id}>
                                        Intento {a.attempt} ·{" "}
                                        {processingStates[a.state] ?? a.state}
                                        {a.profile_version
                                            ? " · Perfil v" + a.profile_version
                                            : ""}
                                    </option>
                                ))}
                            </select>
                        </label>
                        {detail.data.attempts
                            .filter((a) => a.job_id === job)
                            .map((a) => (
                                <div className="attempt-summary" key={a.job_id}>
                                    <span
                                        className={"intake-status " + a.state}
                                    >
                                        {processingStates[a.state] ?? a.state}
                                    </span>
                                    {a.reason && <p>{cause(a.reason)}</p>}
                                    {a.model && (
                                        <p className="muted">
                                            {a.model} · Tokens informados:{" "}
                                            {a.input_tokens + a.output_tokens}
                                        </p>
                                    )}
                                </div>
                            ))}
                        {!detail.data.can_read_content ? (
                            <p className="empty-state">
                                Tu cuenta puede consultar el estado. La lectura
                                de metadatos requiere permiso de contenido.
                            </p>
                        ) : (
                            job && <Result key={job} document={id} job={job} />
                        )}
                    </>
                )
            )}
        </Modal>
    );
}
