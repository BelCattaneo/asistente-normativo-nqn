"""Lo que sale del sistema cuando el sistema se niega a contestar.

Ítem opcional de la consigna —*«una acción final disparada
automáticamente»*— y `#48` fija el criterio: **tiene que cruzar el
borde**, un formulario precargado no califica.

Qué sale y cuándo lo decidió §E: el **aviso de derivación a Dirección de
Personal** cuando la política se abstiene, con el caso resumido, la norma
aplicada y el motivo. No es una notificación de cortesía: una abstención
que nadie recibe es un directivo esperando una respuesta que no va a
llegar, y el proyecto existe para no dejarlo ahí.

**Nada sale sin que el directivo lo pida** (`#47`). El aviso se arma al
resolver y se entrega en un segundo acto, explícito. La separación no es
ceremonia: el lab de la cátedra la escribe igual —*«quien aprueba es el
directivo, después de ver la respuesta; no va en el camino de leer una
respuesta»*— y es lo que hace que leer sea gratis y mandar sea un acto.

Y el aviso lleva **el sello de vigencia**, que §F dejó de tratar como
adorno: el corpus base es de 1973 y está superado para los procedimientos
de salud, así que un aviso sin fecha de cosecha es un aviso que no se
puede fechar después.
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from kg.ficha import Case
from policies.gate import Outcome, Verdict

#: Dónde se registra lo que el sistema produjo, haya salido o no. Append
#: only y fuera de `data/`, porque es historia y no un artefacto que un
#: `make` pueda rehacer.
LEDGER = Path("logs/derivaciones.jsonl")

#: De dónde se cosechó el corpus. Va en el sello.
SOURCE = "neuquen.edu.ar"


@dataclass(frozen=True)
class Seal:
    """El sello de vigencia, que §F hace obligatorio.

    *«Tener 100 documentos no prueba tenerlos todos»*. El sello no promete
    completitud: dice **de cuándo** es lo que el sistema leyó, que es lo
    único que se puede prometer y lo que permite fechar una respuesta
    cuando el CPE publique la próxima resolución.
    """

    harvested: str
    documents: int
    source: str = SOURCE

    def __str__(self) -> str:
        return (
            f"corpus cosechado de {self.source} al {self.harvested}, "
            f"{self.documents} documentos"
        )


def seal_of(records: list[dict]) -> Seal:
    """El sello del corpus que se usó.

    **La fecha más vieja y no la más nueva**: el sello dice desde cuándo
    puede estar desactualizado algo de lo que se leyó, y la más nueva
    prometería una frescura que el documento más viejo no tiene. Medido,
    el corpus tiene dos fechas y 763 de sus 1.667 pasajes son de la vieja.

    `[i]` **Cuenta los pasajes que se le pasan, y el borde le pasa los que
    el producto puede alcanzar.** Medido, da 100 documentos: las 86 hojas
    del Manual son nodos del grafo y no pasajes, así que no entran; y
    cuenta por nombre de archivo, de modo que los dos escaneos distintos
    del Régimen que §M32 encontró bajo el mismo nombre cuentan como uno.
    Las dos cosas subestiman, que es la dirección en la que un sello puede
    equivocarse.

    `[!]` **Y por eso el filtro lo aplica el llamador y no esta función.**
    Desde `#114` el producto no busca la segunda copia de tres documentos
    parseados, y la del Estatuto es el único registro de su nombre de
    archivo: pasarle `hybrid.records` entero diría 101 cuando el sistema
    llega a 100 — un sobreconteo, que es la dirección en la que el párrafo
    de arriba promete que **no** se equivoca. Quién puede alcanzar qué es
    del recuperador, así que la decisión vive en `api.py` y acá se cuenta
    lo que llega.
    """
    dates = {
        record["source"]["harvested_on"]
        for record in records
        if record.get("source", {}).get("harvested_on")
    }
    if not dates:
        raise ValueError("ningún pasaje dice cuándo se cosechó: el sello sería una fecha inventada")
    return Seal(
        harvested=min(dates),
        documents=len({r["source"]["document"] for r in records if r.get("source")}),
    )


#: Cuántos caracteres del digest entran en la referencia. Ocho: alcanzan
#: para distinguir las consultas de una jornada sin convertir el aviso en
#: una cadena que nadie puede leer en voz alta por teléfono.
REFERENCE = 8


def reference(asked: str) -> str:
    """Con qué se nombra una consulta sin escribir lo que dice.

    **Correlaciona, no anonimiza, y la diferencia va escrita porque es la
    que se puede prometer.** Dos avisos de la misma pregunta traen la
    misma referencia, así que Dirección de Personal puede ver que un caso
    se repite y el directivo puede decir «es el mío» recalculándola sobre
    su propia consulta. Lo que **no** hace es volver la pregunta
    irrecuperable: son ocho caracteres de un digest de un texto corto, y
    cualquiera con una lista de preguntas candidatas confirma una
    sospecha probándolas. Si alguna vez hace falta esa propiedad, lo que
    la da es una sal que no se persiste — y el precio es perder la
    correlación entre corridas.

    Lo que sí garantiza es lo que §F pedía: que **el contenido del caso no
    quede escrito**. El riesgo 1 de §M36 es un log con
    `«una docente con cancer de mama necesita licencia, DNI 20123456»`, y
    contra eso ocho caracteres de hash son la diferencia entre guardar un
    dato de salud de una persona identificable y no guardarlo.

    Pliega espacios y mayúsculas para que la misma pregunta escrita con
    otro espaciado dé la misma referencia; no pliega tildes, porque dos
    preguntas que difieren en una tilde son la misma consulta sólo por
    coincidencia y acá no hay nada que ganar uniéndolas.
    """
    plain = " ".join(asked.split()).lower()
    return hashlib.sha256(plain.encode("utf-8")).hexdigest()[:REFERENCE]


@dataclass(frozen=True)
class Derivation:
    """El aviso, con todo lo que Dirección de Personal necesita para actuar.

    `[!]` **Sin la consulta, y eso es el ítem de seguridad y no una
    omisión.** Este aviso se escribe en el registro y se manda por el
    webhook, y el `Art. 4°` del Régimen son licencias por enfermedad,
    largo tratamiento y maternidad: persistir el texto del caso es
    guardar datos de salud de docentes identificables, y mandarlo por el
    webhook es además sacarlos de la máquina. §F lo tenía escrito antes
    de que esto existiera —*«o no se persiste el contenido de los casos,
    o se anonimiza antes de escribir; esto ES el ítem de seguridad»*— y
    la primera versión de este módulo hacía exactamente lo que esa nota
    advertía. Que el archivo esté gitignoreado no es protección.

    Lo que queda es lo que alcanza para actuar: **por qué** no se pudo
    resolver (`rule`, `because`), **con qué** se intentó (`entry`,
    `cited`), para **quién** (`escalafon`, que es una categoría de puesto
    y no una persona) y **cuándo** (`raised_at`, `seal`). La consulta se
    nombra con `reference` y no se escribe.
    """

    reference: str
    escalafon: str | None
    rule: str
    because: str
    entry: str | None
    cited: tuple[str, ...]
    seal: str
    raised_at: str

    def as_text(self) -> str:
        """El aviso en prosa, que es lo que una persona lee."""
        lines = [
            "El asistente normativo no pudo resolver una consulta y la deriva.",
            "",
            f"Consulta: no se transmite · referencia {self.reference}",
            f"Escalafón: {self.escalafon or 'no declarado'}",
            "",
            f"Motivo: {self.because}",
            f"Regla: {self.rule}",
        ]
        if self.entry:
            lines.append(f"Entró por: {self.entry}")
        if self.cited:
            lines += ["Normativa consultada:", *(f"  - {c}" for c in self.cited)]
        lines += ["", f"[{self.seal}]", f"[generado {self.raised_at}]"]
        return "\n".join(lines)


def derivation(case: Case, verdict: Verdict, cited: tuple[str, ...], seal: Seal,
               entry: str | None = None, now: datetime | None = None) -> Derivation:
    """El aviso de una abstención, o `None` si no hubo abstención.

    Lanza en vez de devolver vacío cuando el veredicto **emite**: derivar
    una respuesta que el sistema sí pudo dar sería mandarle a Dirección de
    Personal trabajo que no tiene que hacer, y hacerlo en silencio es
    peor que fallar.
    """
    if verdict.outcome is Outcome.EMIT:
        raise ValueError(
            f"la política decidió «{verdict.rule}» y emite: no hay nada que derivar"
        )
    return Derivation(
        reference=reference(case.asked),
        escalafon=case.escalafon,
        rule=verdict.rule,
        because=verdict.because,
        entry=entry,
        cited=cited,
        seal=str(seal),
        raised_at=(now or datetime.now(UTC)).isoformat(timespec="seconds"),
    )


class Outbox(Protocol):
    """Por dónde sale. Un protocolo porque el destino es configuración."""

    def deliver(self, notice: Derivation) -> str: ...


@dataclass(frozen=True)
class ToLedger:
    """El destino por omisión: el registro, sin salir a ningún lado.

    No cruza el borde y por lo tanto **no es la acción que la consigna
    pide** — es la red de abajo. Todo lo que el sistema produce queda
    anotado haya salido o no, que es la regla 10: lo que no se puede
    entregar se reporta, no se descarta.
    """

    path: Path = LEDGER

    def deliver(self, notice: Derivation) -> str:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as ledger:
            ledger.write(json.dumps(asdict(notice), ensure_ascii=False) + "\n")
        return f"anotado en {self.path}"


#: Los esquemas por los que el aviso puede salir. `https` y nada más, con
#: `http` admitido **sólo contra loopback** para desarrollo.
#:
#: `[!]` **Es el refuerzo que §M36 dejó diseñado y era el único de los
#: tres sin hacer.** `urlopen` acepta cualquier esquema que `urllib`
#: sepa abrir, así que un `DERIVE_TO` mal escrito no fallaba: hacía otra
#: cosa. `file:///...` abre un archivo local y `ftp://` sale por otro
#: puerto, los dos sin un solo aviso.
#:
#: Y el que importa de verdad acá no es el exótico sino `http://`: el
#: aviso lleva la referencia del caso y el sello de vigencia, y el riesgo
#: 2 de §F es **datos de salud de docentes identificables**. Un destino
#: en claro los pone en la red de quien mire. Que sea un `ValueError` y
#: no una advertencia es porque una advertencia se lee después del POST.
SCHEMES = ("https",)

#: Dónde se admite `http`: la máquina de quien desarrolla y nada más.
#: Nombrado y no `in url`, porque `http://localhost.atacante.com` contiene
#: la palabra y no es loopback.
LOOPBACK = ("localhost", "127.0.0.1", "::1", "[::1]")


def crosses(url: str) -> str:
    """La URL, si el aviso puede salir por ahí. `ValueError` si no.

    **Al construir y no al entregar** (regla 2): un destino mal
    configurado tiene que frenar el arranque, no descubrirse en la
    primera derivación — que es justo el caso en que alguien está
    esperando. Falla cerrado y ruidoso.
    """
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme in SCHEMES:
        return url
    if parsed.scheme == "http" and parsed.hostname in LOOPBACK:
        return url
    admitidos = ", ".join(SCHEMES)
    raise ValueError(
        f"el aviso no puede salir por {parsed.scheme or 'una URL sin esquema'!r}: "
        f"sólo {admitidos}, y http contra {', '.join(LOOPBACK[:2])} para desarrollo"
    )


@dataclass(frozen=True)
class ToWebhook:
    """El destino que **sí** cruza el borde: un POST a donde se configure.

    Un webhook y no SMTP a propósito: mandar mail pide credenciales, y
    este repositorio no es lugar para las credenciales de nadie. El
    webhook se configura con una URL y lo que sale es el mismo aviso.

    Registra siempre, salga o no: un aviso que el destino rechazó no
    puede desaparecer, porque entonces nadie sabe que el directivo quedó
    esperando.

    **El esquema se valida al construir** y no al entregar: ver `crosses`.
    """

    url: str
    ledger: ToLedger = ToLedger()
    timeout: int = 10

    def __post_init__(self) -> None:
        crosses(self.url)

    def deliver(self, notice: Derivation) -> str:
        self.ledger.deliver(notice)
        body = json.dumps({"text": notice.as_text(), **asdict(notice)}).encode()
        request = urllib.request.Request(
            self.url, body, {"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as answer:
                return f"entregado, {answer.status}"
        except (urllib.error.URLError, TimeoutError, OSError) as broke:
            return f"no se pudo entregar ({type(broke).__name__}), queda anotado"
