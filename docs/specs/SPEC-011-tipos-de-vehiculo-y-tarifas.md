# SPEC-011 — Tipos de vehículo y tarifas

| Campo | Valor |
|-------|-------|
| Versión | 0.1 |
| Estado | Borrador v0.1 — pendiente de aprobación humana |
| Funcionalidad | Tipos de vehículo y tarifas |
| Actores | Administrador |
| Generado | 2026-11-14 (automático) |

> Fuente: `docs/contexto-reservalavadero.md` + historias de usuario generadas.
> Estructura según la sección 7 de la guía del Specification Agent.

## 1. Objetivo
Permitir al administrador gestionar los tipos de vehículo y definir el precio de cada servicio según el tipo de vehículo.

## 2. Contexto
ReservaLavadero administra reservas de servicios de lavado de vehículos desde un bot de Telegram respaldado por un backend. El problema, la solución, los roles, las reglas de negocio, las decisiones y los RNF transversales están en [`00-contexto-y-decisiones.md`](00-contexto-y-decisiones.md).

## 3. Alcance
- Tipos de vehículo y tarifas: el administrador crea, edita y desactiva los tipos de vehículo (carro, moto, camioneta u otros) y define el precio según tipo de vehículo y servicio; un par servicio + tipo sin tarifa no se puede reservar (BR-24).

Ver también **Fuera de alcance** (§14 de esta SPEC).

## 4. Actores
- **Administrador**

## 5. Requisitos funcionales
- **RF-011-01** [HU-A03] Como administrador, quiero gestionar los tipos de vehículo (crear, editar, desactivar), para adaptar el sistema a mi flota.
- **RF-011-02** [HU-A04] Como administrador, quiero definir las tarifas por tipo de vehículo y servicio, para establecer los precios del negocio.

## 6. Requisitos no funcionales
> Valores medibles por funcionalidad. Los propone el modelo LLM al generar historias (etiquetados **Modelo LLM (propuesta)**) y el equipo los confirma al aprobar esta SPEC: una propuesta no es una decisión (guía §8/§11).

| ID | Categoría | Requisito verificable | Valor |
|----|-----------|----------------------|-------|
| RNF-011-01 | Rendimiento | La respuesta de la gestión de tipos de vehículo y tarifas tarda como máximo 1.5 segundos bajo la carga de referencia RNF-05 | **1.5 s** (Modelo LLM (propuesta), 2026-11-14) |

Aplican RNF-01, RNF-03, RNF-04, RNF-05 y RNF-06 del contexto transversal (`00-contexto-y-decisiones.md`).

## 7. Reglas de negocio
- **BR-03:** Una reserva exige tipo de vehículo, servicio, fecha y franja; la tarifa se deriva del par servicio + tipo de vehículo y la duración del servicio. Desactivar un servicio o tipo de vehículo con reservas futuras no las cancela: se atienden normalmente y deja de ofrecerse para nuevas reservas (DEC-016).
- **BR-04:** Solo el administrador configura datos del lavadero, servicios, tarifas, duración, horarios, capacidad, reglas de reserva y empleados.
- **BR-24:** Un par servicio + tipo de vehículo sin tarifa definida no se puede reservar.

## 8. Flujos principales
- **HU-A03:** el administrador gestiona el tipo de vehículo → el sistema guarda los cambios
- **HU-A04:** el administrador asigna la tarifa → el sistema guarda la relación

## 9. Flujos alternativos
- **HU-A03 (alternativo):** el tipo de vehículo tiene reservas futuras → el sistema avisa y permite desactivar sin afectar las reservas
- **HU-A03 (excepción):** error al guardar el tipo de vehículo → el sistema informa el error y permite reintentar
- **HU-A04 (alternativo):** la tarifa es inválida (negativa, cero o no numérica) → el sistema rechaza el valor
- **HU-A04 (excepción):** error al guardar la tarifa → el sistema informa el error y permite reintentar

## 10. Casos límite
- **HU-A03:** el tipo de vehículo tiene reservas futuras
- **HU-A03:** error al guardar el tipo de vehículo
- **HU-A04:** la tarifa es inválida (negativa, cero o no numérica)
- **HU-A04:** error al guardar la tarifa

**Casos límite de dominio (propuesta del agente, a validar por el equipo):**

- Servicio o tipo de vehículo desactivado con reservas futuras: las reservas se atienden normalmente y deja de ofrecerse para nuevas (BR-03)
- Tipo de vehículo sin tarifa definida para el servicio elegido: el par no se puede reservar (BR-24)

- Confirmación del equipo de los casos límite: **pendiente** (SUG-011-CASOS, guía §2.6).

## 11. Criterios de aceptación
- **AC-011-01** [HU-A03.CA-1] Dado el tipo de vehículo tiene reservas futuras, cuando se desactiva, entonces se permite la desactivación sin afectar reservas confirmadas.
- **AC-011-02** [HU-A04.CA-1] Dado el administrador asigna una tarifa positiva a un par servicio y tipo de vehículo, cuando guarda, entonces se registra la tarifa del par.
- **AC-011-03** [HU-A04.CA-2] Dado el administrador ingresa una tarifa negativa, cero o no numérica, cuando guarda, entonces se rechaza el valor.

## 12. Dependencias
**Externas (propuestas por el agente a partir del contexto, a confirmar):**

- Ninguna dependencia externa identificada en el contexto.

**Entre SPEC:**

- SPEC-010 Catálogo de servicios
- SPEC-015 Identificación y acceso por Telegram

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
| DEC-008 | La **duración** depende solo del servicio; la **tarifa** depende del par servicio + tipo de vehículo. | BR-03 |
| DEC-016 | Desactivar un servicio o tipo de vehículo con reservas futuras **no las cancela**: se atienden normalmente y deja de ofrecerse para nuevas. Un par servicio + tipo **sin tarifa no se puede reservar**. | BR-03, BR-24 |

**Preguntas sugeridas por el agente (§5 pasos 5-6):**

- **SUG-011-CASOS** — **Pendiente** (sugerida por el agente): Casos límite sin analizar (§10) para Tipos de vehículo y tarifas. ¿Qué casos deben especificarse (concurrencia, valores extremos, datos faltantes)? _Propuesta del agente, pendiente de confirmación humana:_ Aceptar los casos límite propuestos en §10: Servicio o tipo de vehículo desactivado con reservas futuras: las reservas se atienden normalmente y deja de ofrecerse para nuevas (BR-03); Tipo de vehículo sin tarifa definida para el servicio elegido: el par no se puede reservar (BR-24).
- **SUG-011-DEP** — **Pendiente** (sugerida por el agente): Dependencias pendientes (§12) para Tipos de vehículo y tarifas. ¿Hay dependencias externas (datos, APIs, permisos)? Responder 'ninguna' si no aplica. _Propuesta del agente, pendiente de confirmación humana:_ Aceptar las dependencias propuestas en §12: depende de las SPEC 010, 015.

## 16. Trazabilidad
| Historia | Requisito | Criterios | Tema |
|----------|-----------|-----------|------|
| HU-A03 | RF-011-01 | AC-011-01 | Gestionar los tipos de vehículo (crear, editar, desactivar) |
| HU-A04 | RF-011-02 | AC-011-02, AC-011-03 | Definir las tarifas por tipo de vehículo y servicio |

## 17. Historial de cambios
| Versión | Fecha | Cambio | Aprobación |
|---------|-------|--------|------------|
| 0.1 | 2026-11-14 | Generación automática desde alcance + historias | Pendiente (humana) |
