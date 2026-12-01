# Plan — mostrar lo encontrado cuando no se puede armar una ficha

## El hallazgo que lo motiva

De los **1.363 pasajes servidos, 124 vienen del Régimen de Licencias**. Los
otros 1.239 salen de documentos cuyo tema es más amplio: 639 del Estatuto
del Docente (disciplina, ascensos, títulos, sanciones), 194 del EPCAPP, y
406 cosechados sobre planta funcional, cabecera de primaria e inicial,
reglamentos, jefatura de departamento, continuidad, y salud y
compatibilidad.

O sea que **el corpus cubre bastante más de lo que el sistema puede
contestar, y el límite no es la recuperación sino el contrato de salida**:
la ficha tiene columnas con forma de licencia y la puerta de entrada al
grafo es un nodo `licence`.

## Qué se quiere, exactamente

Que cuando la política abstiene **por `sin_entrada`** —recuperó pasajes
pertinentes y ninguno es nodo del grafo— la respuesta muestre esos
pasajes con su cita y su enlace, en vez de abstenerse a secas.

**No** se quiere contestar preguntas nuevas. Se quiere dejar de tirar
trabajo que ya se hizo.

## Supuestos, verificados antes de escribir esto

| supuesto | verificado en | estado |
|---|---|---|
| El camino `sin_entrada` ya lleva los pasajes recuperados | `src/answer.py:343-355`, devuelve `passages=passages` | sí |
| El camino `fuera_de_dominio` **no** los lleva, y está bien que no | `src/answer.py:277-282`, sin `passages` | sí |
| La regla existe y su motivo ya distingue los dos casos | `src/policies/gate.py:192-197`, *«ninguno de los pasajes recuperados está en el grafo»* | sí |
| El borde nunca recibe esos pasajes | `src/interfaces/api.py:369-385`, `wording(...)` no los toma | sí |
| El campo `passages` de la API es otra cosa | `src/interfaces/api.py:258,491`, es un conteo del corpus | sí |
| `wording` es el único lugar que arma la respuesta | `src/interfaces/wording.py:151-162` | sí |

**No verificado y hay que verificarlo antes del paso 3**: cuántos de los
60 casos a mano caen hoy en `sin_entrada`. Si son cero, el cambio no
tiene cómo demostrarse sobre el set que decide, y eso hay que saberlo
**antes** de escribir código y no después.

## Qué NO cambia

Esto se escribe para que el alcance no se corra solo mientras se
implementa:

- La ficha y sus columnas.
- La entrada al grafo y su clausura.
- Las 11 reglas, su orden y sus veredictos. La política sigue
  abstiéndose. Esto cambia **qué se muestra al abstenerse**, no la
  decisión.
- El Verificador.
- Los cuatro sets de evaluación.

Si algún paso pide tocar algo de esta lista, el paso está mal planteado.

## El riesgo, y por qué manda la redacción

El argumento central del trabajo es que el sistema **se abstiene en vez de
afirmar sin respaldo**. Mostrar pasajes crudos invita a que un directivo
los lea como respuesta, que es exactamente lo que la abstención evita.

Mitigación, y es parte del entregable y no un adorno: la respuesta tiene
que decir que **no** es una respuesta. Algo como *«esto no es una
licencia que el Manual tabule, así que no puedo armarte una ficha. La
normativa que encontré sobre el tema es ésta, para que la leas vos»*.

Si la redacción no deja eso claro, el cambio empeora el sistema aunque
el código esté bien.

## Pasos, uno por tanda (regla 5)

### 0. Medir antes de tocar

Contar cuántos de los 60 a mano y cuántos de los 100 derivados terminan
hoy en `sin_entrada`, y mirar tres de ellos a mano para confirmar que los
pasajes que traen son realmente pertinentes.

**Qué espero**: un puñado en los 60, porque el set es de licencias.
**Qué vería si el instrumento está roto**: cero en todos lados, o todos.

Si son cero, **el plan se detiene acá** y el hallazgo se escribe como
limitación medida, que era la otra opción.

### 1. Un test que falle

Un caso que hoy cae en `sin_entrada`, afirmando que la respuesta lleva al
menos un pasaje con cita y enlace. Tiene que fallar por la razón correcta,
no por un atributo que no existe.

### 2. Pasar los pasajes al borde

`wording` recibe un argumento nuevo, por omisión vacío. El borde se lo
pasa **sólo** cuando el veredicto es `sin_entrada`, leyendo la regla por
nombre y no el outcome, porque `REFER` lo emiten varias reglas y las
otras no tienen pasajes que mostrar.

### 3. Redactarlo

Con el cuidado de la sección anterior. Acá va la mitad del valor del
cambio.

### 4. Volver a correr los 60

Para confirmar que **no se mueve nada** en los casos que sí contestan.
Esperado: 0 veredictos distintos. Si se mueve alguno, el cambio tocó algo
que esta lista decía que no tocaba.

### 5. Un caso real a mano

Una pregunta de las que el corpus cubre y la ficha no, por ejemplo sobre
compatibilidad de cargos, que tiene norma en el corpus
(`Ley-2783-SALUD-COMPATIBILIDAD.pdf`). Levantar la app y leerlo como lo
leería un directivo.

## Lo que esto deja afuera a propósito

Contestar traslados o incompatibilidades **con ficha** pide contratos de
salida nuevos, y eso toca la entrada al grafo, la ficha, las 11 reglas,
el Verificador y los cuatro sets de evaluación. Además rompería la
comparabilidad, porque todos los números del informe están medidos contra
el alcance actual.

Queda nombrado como mejora futura con su costo, que es distinto de no
haberlo pensado.

## Qué hay que decir en el informe en cualquiera de los dos casos

El límite está identificado y tiene número: **124 de 1.363**. Si el paso
0 dice que no hay casos, eso va igual a la sección de mejoras futuras.
