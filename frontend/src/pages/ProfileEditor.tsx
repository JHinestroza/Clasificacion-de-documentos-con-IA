import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { Plus, Save, Trash2 } from "lucide-react";
import { useAuth } from "../auth";
import { errorMessage } from "../api/client";
import type {
    FieldType,
    ProfileDefinition,
    MetadataField,
} from "../api/processing";
import { Alert, Modal } from "../components/common";

const types: [FieldType, string][] = [
    ["string", "Texto"],
    ["date", "Fecha completa"],
    ["string_list", "Lista de textos"],
    ["integer", "Número entero"],
    ["number", "Número"],
    ["boolean", "Sí o no"],
];
export function ProfileEditor({
    fonds,
    initial,
    close,
    done,
}: {
    fonds: string;
    initial: ProfileDefinition;
    close: () => void;
    done: () => void;
}) {
    const { api } = useAuth();
    const [name, setName] = useState(initial.name);
    const [instructions, setInstructions] = useState(initial.instructions);
    const [fields, setFields] = useState(() =>
        initial.fields.map((field, i) => ({
            id: "initial-" + i,
            field: structuredClone(field),
        })),
    );
    const [busy, setBusy] = useState(false),
        [error, setError] = useState("");
    const next = useRef(0);
    function update(id: string, patch: Partial<MetadataField>) {
        setFields((previous) =>
            previous.map((row) =>
                row.id === id
                    ? {
                          ...row,
                          field: { ...row.field, ...patch },
                      }
                    : row,
            ),
        );
    }
    async function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        setBusy(true);
        setError("");
        try {
            await api.processing.saveProfile(
                fonds,
                {
                    name,
                    instructions,
                    fields: fields.map((row) => row.field),
                },
                String(data.get("reason")).trim(),
            );
            done();
        } catch (e) {
            setError(errorMessage(e));
        } finally {
            setBusy(false);
        }
    }
    return (
        <Modal title="Nueva versión del perfil" onClose={close} busy={busy}>
            <form
                className="metadata-profile-form"
                onSubmit={(e) => void save(e)}
            >
                <p className="muted">
                    La nueva versión se aplicará a los próximos intentos. El
                    historial de versiones y los resultados anteriores se
                    conservan.
                </p>
                {error && <Alert>{error}</Alert>}
                <label>
                    Nombre del perfil
                    <input
                        value={name}
                        maxLength={100}
                        required
                        disabled={busy}
                        onChange={(e) => setName(e.target.value)}
                    />
                </label>
                <label>
                    Instrucciones de descripción
                    <textarea
                        value={instructions}
                        maxLength={16000}
                        required
                        rows={5}
                        disabled={busy}
                        onChange={(e) => setInstructions(e.target.value)}
                    />
                    <span className="field-help">
                        Define qué buscar, el fondo y las categorías
                        documentales.
                    </span>
                </label>
                <div className="section-heading">
                    <h3>Campos a recuperar</h3>
                    <span className="muted">{fields.length} de 32</span>
                </div>
                {fields.map(({ id, field }, index) => (
                    <fieldset
                        className="metadata-field"
                        key={id}
                        disabled={busy}
                    >
                        <legend>Campo {index + 1}</legend>
                        <div className="metadata-field-grid">
                            <label>
                                Etiqueta
                                <input
                                    aria-label={
                                        "Etiqueta del campo " + (index + 1)
                                    }
                                    value={field.label}
                                    required
                                    maxLength={100}
                                    onChange={(e) =>
                                        update(id, { label: e.target.value })
                                    }
                                />
                            </label>
                            <label>
                                Identificador
                                <input
                                    value={field.key}
                                    required
                                    maxLength={48}
                                    pattern="[a-z][a-z0-9_]{0,47}"
                                    onChange={(e) =>
                                        update(id, { key: e.target.value })
                                    }
                                />
                            </label>
                            <label>
                                Tipo de dato
                                <select
                                    value={field.type}
                                    onChange={(e) =>
                                        update(id, {
                                            type: e.target.value as FieldType,
                                            choices: [],
                                        })
                                    }
                                >
                                    {types.map(([value, label]) => (
                                        <option key={value} value={value}>
                                            {label}
                                        </option>
                                    ))}
                                </select>
                            </label>
                            <label>
                                Máximo de caracteres
                                <input
                                    type="number"
                                    min={1}
                                    max={10000}
                                    required
                                    value={field.max_length}
                                    onChange={(e) =>
                                        update(id, {
                                            max_length: Number(e.target.value),
                                        })
                                    }
                                />
                            </label>
                            {field.type === "string_list" && (
                                <label>
                                    Máximo de elementos
                                    <input
                                        type="number"
                                        min={1}
                                        max={200}
                                        required
                                        value={field.max_items}
                                        onChange={(e) =>
                                            update(id, {
                                                max_items: Number(
                                                    e.target.value,
                                                ),
                                            })
                                        }
                                    />
                                </label>
                            )}
                            {field.type === "string" && (
                                <label>
                                    Categorías permitidas
                                    <input
                                        value={field.choices.join(", ")}
                                        placeholder="Opcional, separadas por coma"
                                        maxLength={5000}
                                        onChange={(e) =>
                                            update(id, {
                                                choices: e.target.value
                                                    ? e.target.value
                                                          .split(",")
                                                          .map((x) => x.trim())
                                                    : [],
                                            })
                                        }
                                    />
                                </label>
                            )}
                        </div>
                        <div className="metadata-field-footer">
                            <label className="checkbox-label">
                                <input
                                    type="checkbox"
                                    checked={field.required}
                                    onChange={(e) =>
                                        update(id, {
                                            required: e.target.checked,
                                        })
                                    }
                                />
                                Obligatorio al completar
                            </label>
                            <button
                                type="button"
                                className="button subtle"
                                disabled={fields.length === 1}
                                aria-label={"Quitar campo " + (index + 1)}
                                onClick={() =>
                                    setFields((previous) =>
                                        previous.filter((row) => row.id !== id),
                                    )
                                }
                            >
                                <Trash2 size={15} aria-hidden="true" />
                                Quitar
                            </button>
                        </div>
                    </fieldset>
                ))}
                <button
                    type="button"
                    className="button"
                    disabled={busy || fields.length >= 32}
                    onClick={() => {
                        const id = next.current++;
                        setFields((previous) => [
                            ...previous,
                            {
                                id: "new-" + id,
                                field: {
                                    key: "campo_" + (id + 1),
                                    label: "Nuevo campo",
                                    type: "string",
                                    required: false,
                                    max_length: 1000,
                                    max_items: 100,
                                    choices: [],
                                },
                            },
                        ]);
                    }}
                >
                    <Plus size={16} aria-hidden="true" />
                    Agregar campo
                </button>
                <label>
                    Motivo de esta versión
                    <input
                        name="reason"
                        required
                        minLength={3}
                        maxLength={500}
                        disabled={busy}
                        placeholder="Qué cambia y por qué"
                    />
                </label>
                <div className="form-actions">
                    <button
                        type="button"
                        className="button"
                        disabled={busy}
                        onClick={close}
                    >
                        Cancelar
                    </button>
                    <button className="button primary" disabled={busy}>
                        <Save size={16} aria-hidden="true" />
                        {busy ? "Guardando…" : "Guardar nueva versión"}
                    </button>
                </div>
            </form>
        </Modal>
    );
}
