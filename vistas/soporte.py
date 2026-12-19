"""Panel de soporte: los fallos de la app para arreglarlos y la recuperación de cuentas (contraseña olvidada, cuenta
desactivada o sesiones abiertas en otro equipo)."""
import pandas as pd
import streamlit as st
from sqlalchemy import func, select

from core import cuenta, errores, sesion
from core.auth import NOMBRES_ROL, require_login
from core.db import get_session
from core.estilo import datos, encabezado, titulo
from models.schema import Sesion, Usuario

user = require_login(["soporte"])

encabezado("Panel de soporte", "Errores de la app para arreglarlos y recuperación de cuentas de alumnos y maestros.",
           "shield", chips=[("user", f"Sesión de {user['nombre']}")])

recientes_errores = errores.recientes(dias=7)
with get_session() as s:
    inactivas = s.scalar(select(func.count(Usuario.id)).where(Usuario.activo.is_(False))) or 0
    sesiones = s.scalar(select(func.count(Sesion.id))) or 0
datos([{"icono": "zap", "etiqueta": "Errores", "valor": len(recientes_errores), "detalle": "en los últimos 7 días",
        "tono": "ambar"},
       {"icono": "layers", "etiqueta": "Tipos de fallo", "valor": recientes_errores["tipo"].nunique()
        if not recientes_errores.empty else 0, "detalle": "distintos esta semana", "tono": "violeta"},
       {"icono": "lock", "etiqueta": "Cuentas inactivas", "valor": inactivas, "detalle": "se pueden reactivar",
        "tono": "cielo"},
       {"icono": "key", "etiqueta": "Sesiones recordadas", "valor": sesiones, "detalle": "abiertas con «Recordarme»",
        "tono": "verde"}])

st.write("")
tab_err, tab_cuentas = st.tabs([
    f":material/bug_report: Errores ({len(recientes_errores)})" if len(recientes_errores) else ":material/bug_report: Errores",
    ":material/lock_reset: Recuperar cuentas",
])

# Errores de la app
with tab_err:
    titulo("shield", "Errores de los últimos 7 días")
    if recientes_errores.empty:
        st.success("No hay errores registrados esta semana.", icon=":material/check_circle:")
    else:
        st.caption("Se guardan los fallos del tutor, del material, de la retícula y de cualquier página, sin contraseñas ni "
                   "claves. Los que más se repiten van primero.")
        st.dataframe(errores.por_tipo(7), hide_index=True, column_config={
            "último": st.column_config.DatetimeColumn("último", format="DD/MM/YYYY HH:mm")})
        origenes = ["Todos"] + sorted(recientes_errores["origen"].unique())
        origen = st.selectbox("Ver el detalle de", origenes, key="errores_origen")
        detalle = recientes_errores if origen == "Todos" else recientes_errores[recientes_errores["origen"] == origen]
        st.dataframe(detalle.drop(columns=["detalle"]), hide_index=True, column_config={
            "fecha": st.column_config.DatetimeColumn("fecha", format="DD/MM/YYYY HH:mm")})
        por_id = detalle.set_index("id")
        elegido = st.selectbox("Seguimiento técnico del fallo", list(por_id.index), key="errores_id",
                               format_func=lambda i: f"#{i} · {por_id.loc[i, 'tipo']}")
        if elegido is not None:
            st.code(por_id.loc[elegido, "detalle"] or "(sin detalle)", language=None)
        if st.button("Borrar los registros con más de 30 días", icon=":material/delete:", key="errores_purgar"):
            st.toast(f"Se borraron {errores.borrar_anteriores(30)} registros.")

# Recuperar cuentas
with tab_cuentas:
    titulo("key", "Recuperar una cuenta")
    st.caption("Busca a quien pidió ayuda: puedes darle una contraseña nueva, reactivar su cuenta o cerrar las sesiones "
               "que dejó abiertas en otro equipo. Entrega la contraseña por un medio seguro y pídele que la cambie al entrar.")
    buscar = st.text_input("Buscar cuenta", placeholder="Nombre o correo", key="soporte_buscar",
                           icon=":material/search:").strip().lower()
    with get_session() as s:
        usuarios = s.scalars(select(Usuario).where(Usuario.id != user["id"]).order_by(Usuario.nombre)).all()
        n_sesiones = dict(s.execute(select(Sesion.usuario_id, func.count()).group_by(Sesion.usuario_id)).all())
    if buscar:
        usuarios = [u for u in usuarios if buscar in f"{u.nombre} {u.email}".lower()]
    if not buscar:
        st.info("Escribe el nombre o el correo de la cuenta que hay que recuperar.", icon=":material/info:")
    elif not usuarios:
        st.warning("No hay ninguna cuenta con ese nombre o correo.", icon=":material/search_off:")
    else:
        st.dataframe(pd.DataFrame([{"nombre": u.nombre, "correo": u.email, "rol": NOMBRES_ROL.get(u.rol, u.rol),
                                    "activa": u.activo, "sesiones": n_sesiones.get(u.id, 0)} for u in usuarios[:50]]),
                     hide_index=True, column_config={"activa": st.column_config.CheckboxColumn("activa", width="small")})
        opciones = {u.id: f"{u.nombre} ({u.email})" for u in usuarios[:50]}
        uid = st.selectbox("Cuenta", list(opciones), format_func=opciones.get, key="soporte_cuenta")
        elegido = next(u for u in usuarios if u.id == uid)
        col_pw, col_estado = st.columns([1.2, 1], gap="large")
        with col_pw, st.container(border=True):
            titulo("lock", "Nueva contraseña", nivel=4)
            with st.form("soporte_password", clear_on_submit=True, border=False):
                nueva = st.text_input("Contraseña nueva", type="password", help=cuenta.REGLA)
                confirmar = st.text_input("Confírmala", type="password")
                if st.form_submit_button("Restablecer contraseña", type="primary", icon=":material/lock_reset:",
                                         width="stretch"):
                    if nueva != confirmar:
                        st.error("La confirmación no coincide.", icon=":material/error:")
                    else:
                        ok, mensaje = cuenta.restablecer_password(user["id"], uid, nueva)
                        (st.success if ok else st.error)(mensaje, icon=":material/check_circle:" if ok else ":material/error:")
        with col_estado, st.container(border=True):
            titulo("shield", "Estado de la cuenta", nivel=4)
            st.markdown(f"**{elegido.nombre}** · {NOMBRES_ROL.get(elegido.rol, elegido.rol)}  \n"
                        + (":green[Activa]" if elegido.activo else ":red[Desactivada]")
                        + f" · {n_sesiones.get(uid, 0)} sesión(es) recordada(s)")
            if st.button("Desactivar cuenta" if elegido.activo else "Reactivar cuenta", width="stretch",
                         icon=":material/block:" if elegido.activo else ":material/how_to_reg:", key="soporte_activo"):
                with get_session() as s:
                    u = s.get(Usuario, uid)
                    u.activo = not u.activo
                st.rerun()
            if st.button("Cerrar sus sesiones abiertas", width="stretch", icon=":material/logout:",
                         key="soporte_sesiones", disabled=not n_sesiones.get(uid)):
                sesion.revocar_todas(uid)
                st.toast("Sesiones cerradas: tendrá que volver a iniciar sesión.", icon=":material/logout:")
                st.rerun()
