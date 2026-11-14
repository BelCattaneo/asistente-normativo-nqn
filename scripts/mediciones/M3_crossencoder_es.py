from sentence_transformers import CrossEncoder
q = "Un profesor pide licencia para participar de un evento deportivo. Que licencia le corresponde y con que condiciones?"
cands = {
 "GOLD Art.6 h) tipo de licencia":
   "h) Actividades deportivas no rentadas, ya sean integrando delegaciones representativas o para participar de selecciones previas.",
 "GOLD Art.7 h) condiciones":
   "h) La licencia por actividades deportivas no rentadas se acordara con goce de sueldo, cuando sea para justas internacionales, a requerimiento expreso del agente designado miembro integrante de delegacion o participante de seleccion previa, quien debera acompanar la constancia respectiva, expedida por el Comite Olimpico Argentino, Confederacion Argentina de Deportes o Union Argentina de Rugby.",
 "distractor Art.6 c) examenes":
   "c) Para rendir examenes: hasta veintiocho (28) dias laborables por ano calendario.",
 "distractor Art.6 g) matrimonio":
   "g) Matrimonio: del agente diez (10) dias laborables; de sus hijos: dos (2) dias laborables.",
 "distractor Art.3 a) licencia anual":
   "a) Sera fijada de conformidad con la antiguedad que registre el agente al 31 de diciembre. Hasta cinco (5) anos de antiguedad: veinte (20) dias corridos.",
 "distractor Art.8 a) nacimiento":
   "a) Nacimiento: de hijos del agente varon: dos (2) dias laborables.",
 "distractor Estatuto deportes (tabla de cargos)":
   "Deportivos 98 1.002 1.100 Deportivos 93 916 1.009 Deportivos 89 826 915",
}
m = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
k = list(cands); s = m.predict([(q, cands[x]) for x in k])
print("QUERY (es):", q, "\n")
for name, sc in sorted(zip(k, s), key=lambda t: -t[1]):
    print(f"  {sc:+8.3f}  {name}")
