# SPEC-015 — Identificación y acceso por Telegram

| Campo | Valor |
|-------|-------|
| Versión | 0.2 |
| Estado | Borrador v0.2 — pendiente de aprobación humana |
| Funcionalidad | Identificación y acceso por Telegram |
| Actores | Cliente, Empleado, Administrador |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Reconocer al usuario por su cuenta de Telegram, registrar al cliente y controlar el acceso por rol y por lavadero en el backend.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Identificación y acceso por Telegram: un solo bot; reconocimiento del usuario por su cuenta de Telegram; el cliente se asocia a un lavadero al iniciar el bot con un enlace de inicio que lleva el identificador del lavadero (si el enlace no trae un lavadero válido, se le pide usar el enlace del lavadero; excepción DEC-020: un `/start` sin enlace de un usuario con exactamente una membresía activa se reconoce y muestra su menú) y se registra con su nombre (el ID de Telegram es automático); el administrador inicial se carga por script y los empleados los vincula el administrador por su ID de Telegram; control de acceso por rol y por lavadero en el backend (DEC-010).

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Cliente**
- **Empleado**
- **Administrador**

## 5. Requisitos funcionales
- **RF-015-01** [HU-C09] Como cliente, quiero identificarme y registrarme con mi cuenta de Telegram para acceder a mis reservas, para tener acceso seguro a mis datos.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-015-01 | Rendimiento | La respuesta de la identificación y el acceso por Telegram tarda como máximo 1 segundo bajo la carga de referencia RNF-05 | **1 s** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-06:** Toda operación verifica en el backend el usuario, su rol y el lavadero al que pertenece. La información de cada lavadero está separada de la de los demás.
- **BR-11:** Telegram es la interfaz principal; ningún control crítico se confía solo a la interfaz del bot.
- **BR-17:** No hay rol de super-administrador de plataforma: solo existen cliente, empleado y administrador del lavadero. Todos los datos llevan el identificador del lavadero para mantenerlos separados.
- **BR-19:** Hay un solo bot. El cliente se asocia a un lavadero al iniciar el bot con un enlace de inicio que lleva el identificador del lavadero. El administrador inicial se carga por script; los empleados los vincula el administrador por su ID de Telegram, que el empleado obtiene con el comando `/miid`. Un usuario tiene un solo rol por lavadero; un cliente puede tener perfil en varios lavaderos (abrir otro enlace crea un perfil nuevo en ese lavadero). Vincular como empleado a quien ya es cliente de ese lavadero le cambia el rol y conserva su historial (DEC-018).

## 8. Flujos principales
- **HU-C09:** el cliente inicia el bot con el enlace del lavadero → el sistema registra al cliente con su ID de Telegram

## 9. Flujos alternativos
- **HU-C09 (alternativo):** el usuario ya está registrado en ese lavadero → el sistema reconoce al usuario y muestra su menú
- **HU-C09 (alternativo, DEC-020):** el usuario inicia con `/start` sin enlace y tiene exactamente una membresía activa → el sistema lo reconoce y muestra su menú; sin perfil, con varias membresías activas o solo inactivas → se solicita el enlace del lavadero
- **HU-C09 (excepción):** el backend no responde al registro → el sistema informa el error y permite reintentar

## 10. Casos límite
- **HU-C09:** el usuario ya está registrado en ese lavadero
- **HU-C09:** el backend no responde al registro

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Usuario de Telegram sin registro o sin rol asignado en el lavadero (BR-06)
- Enlace de inicio sin un lavadero válido (BR-19)

- Confirmación del equipo de los casos límite: **pendiente** (SUG-015-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-015-01** [HU-C09.CA-1] Dado el usuario inicia el bot, cuando se registra, entonces se solicita el nombre y se asocia el ID de Telegram.
- **AC-015-02** [HU-C09.CA-2] Dado el enlace no tiene un lavadero válido (y el usuario no es reconocido por AC-015-05), cuando el usuario inicia, entonces se solicita el uso del enlace correcto del lavadero.
- **AC-015-03** [HU-C09.CA-3] Dado el usuario ya está registrado en ese lavadero, cuando inicia el bot, entonces se reconoce y no se duplica su perfil.
- **AC-015-04** [HU-C09.CA-4] Dado un usuario sin perfil ni rol en el lavadero, cuando intenta operar, entonces el backend lo rechaza y se le indica el enlace del lavadero.
- **AC-015-05** [HU-C09.CA-5] [DEC-020] Dado el usuario inicia el bot sin enlace (`/start` sin identificador de lavadero), cuando tiene exactamente una membresía activa, entonces se reconoce y se muestra el menú de su rol en ese lavadero sin duplicar su perfil; cuando no tiene perfil, tiene varias membresías activas o solo membresías inactivas, entonces se solicita el uso del enlace correcto del lavadero.

## 12. Dependencias
**Externas (propuestas por el agente a partir del contexto, a confirmar):**

- Telegram Bot API (interfaz principal del bot)

**Entre SPEC:**

- No depende de otras SPEC.

> **Pendiente:** dependencias técnicas concretas (lenguaje, framework, base de datos, despliegue): corresponden a la etapa de arquitectura, no definida en este documento.

## 13. Restricciones
- No hay restricciones adicionales documentadas en el documento de alcance. Las restricciones técnicas (plataforma, APIs, base de datos, despliegue) se definen en la etapa de arquitectura (guía §2.10) y se agregan aquí cuando existan.

## 14. Fuera de alcance
- Pagos en línea, pasarelas de pago y cualquier manejo de dinero (solo se **muestran** tarifas).
- Facturación electrónica y contabilidad.
- Control de inventario de insumos y nómina del lavadero.
- Recogida o entrega del vehículo a domicilio.
- Integración obligatoria con otros aplicativos (cualquier integración es complementaria y no condiciona el funcionamiento básico).
- Aplicación móvil nativa o web independiente de Telegram.
- Definiciones tecnológicas (lenguaje, framework, base de datos, arquitectura) en este documento.

## 15. Preguntas abiertas
_El documento de contexto no tiene preguntas abiertas (OPEN-Q)._

**Decisiones tomadas que aplican a esta SPEC:**

| ID | Decisión | Se refleja en |
|----|----------|---------------|
| DEC-005 | Sin super-administrador; los lavaderos se crean con datos iniciales; todo dato lleva el identificador del lavadero. | BR-17 |
| DEC-010 | Un solo bot. El cliente se asocia a un lavadero al iniciar el bot con un **enlace de inicio** que lleva el identificador del lavadero. El administrador inicial se carga por script; los empleados los vincula el administrador por su ID de Telegram. No hay permisos granulares: el rol empleado es fijo (BR-05). | BR-19 |
| DEC-018 | Un usuario tiene **un solo rol por lavadero**. Un cliente puede tener perfil en varios lavaderos (abrir otro enlace crea un perfil nuevo en ese lavadero). Vincular como empleado a quien ya es cliente de ese lavadero le cambia el rol y conserva su historial. El empleado obtiene su ID con el comando `/miid`. | BR-19 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-015-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Identificación y acceso por Telegram. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Usuario de Telegram sin registro o sin rol asignado en el lavadero (BR-06); Enlace de inicio sin un lavadero válido (BR-19).
- **SUG-015-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Identificación y acceso por Telegram. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: Telegram Bot API (interfaz principal del bot).

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-C09 | RF-015-01 | AC-015-01, AC-015-02, AC-015-03, AC-015-04, AC-015-05 | Identificarme y registrarme con mi cuenta de Telegram para acceder a mis reservas |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
| 0.2 | 2026-11-15 | Añade AC-015-05 y concilia AC-015-02 y §3/§9 con DEC-020 (`/start` sin enlace, P15-07) | Decisión del estudiante (DEC-020); aprobación formal pendiente |
