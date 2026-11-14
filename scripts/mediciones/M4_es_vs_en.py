from sentence_transformers import CrossEncoder
m = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
# mismo contenido, dos idiomas
es_q = "Que licencia corresponde a un docente para participar de un evento deportivo y con que condiciones?"
en_q = "What leave is a teacher entitled to for participating in a sporting event, and under what conditions?"
es_d = ("La licencia por actividades deportivas no rentadas se acordara con goce de sueldo, cuando sea para "
        "justas internacionales, a requerimiento expreso del agente designado miembro integrante de delegacion, "
        "quien debera acompanar la constancia expedida por el Comite Olimpico Argentino.")
en_d = ("Leave for non-paid sporting activities shall be granted with full pay when it is for international "
        "competitions, at the express request of the employee appointed as a member of the delegation, who must "
        "attach the certificate issued by the Argentine Olympic Committee.")
off  = "El agente debera presentar la solicitud de licencia anual ordinaria antes del 31 de diciembre."
off_en = "The employee must submit the ordinary annual leave request before December 31."
tests = [("ES query / ES doc (RELEVANTE)", es_q, es_d), ("EN query / EN doc (RELEVANTE)", en_q, en_d),
         ("ES query / EN doc (cross-ling)", es_q, en_d), ("EN query / ES doc (cross-ling)", en_q, es_d),
         ("ES query / ES doc IRRELEVANTE",  es_q, off),  ("EN query / EN doc IRRELEVANTE",  en_q, off_en)]
sc = m.predict([(q, d) for _, q, d in tests])
for (name, _, _), s in zip(tests, sc):
    print(f"  {s:+8.3f}   {name}")
print()
print(f"  separacion relevante-vs-irrelevante en ES: {sc[0]-sc[4]:+.3f}")
print(f"  separacion relevante-vs-irrelevante en EN: {sc[1]-sc[5]:+.3f}")
