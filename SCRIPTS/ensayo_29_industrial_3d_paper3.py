import os
import time
import xml.etree.ElementTree as ET
import openmc
import matplotlib.pyplot as plt
import numpy as np
from datetime import datetime

# =============================================================================
# CONFIGURACIÓN DE EJECUCIÓN
# =============================================================================
# True  -> Piloto rápido (~30-60 s): valida geometría, cortes XY/XZ/YZ y tallies (500k historias/lib)
# False -> Tirada de producción (100M historias/lib = 200M totales)
MODO_PILOTO = True

# Potencias térmicas de fusión de referencia para escalar flujo y mW/cm3 en imanes
POTENCIAS_REF_MW = [100.0, 500.0]
E_FUSION_DT_J = 17.58e6 * 1.602176634e-19  # 17.58 MeV por reacción D-T -> J/neutrón de fuente
EV_TO_J = 1.602176634e-19

etiqueta_modo = "PILOTO (500k)" if MODO_PILOTO else "PRODUCCIÓN (100M)"
print(f"[INFO] Iniciando Ensayo 29 [{etiqueta_modo}]: Tapa Reproductora 3D + Tapón X/Y + Métricas Imanes...")

carpeta_resultados = "/run/media/tato/unadetres/e-Lab_GenTechnionB/2ª PARTE GenTechnionB/Resultados_29"
os.makedirs(carpeta_resultados, exist_ok=True)

# 1. RUTAS DE LIBRERÍAS BLINDADAS Y COMPROBACIÓN AUTOMÁTICA DE FOTONES
librerias = {
    "FENDL-3.2": "/run/media/tato/unadetres/e-Lab_GenTechnionB/2ª PARTE GenTechnionB/Librerias FENDL 3-ENDF B8/cross_sections_fendl32_photon_endfb8.xml",
    "ENDF-B-VIII.0": "/run/media/tato/unadetres/e-Lab_GenTechnionB/2ª PARTE GenTechnionB/Librerias FENDL 3-ENDF B8/ENDF-B VIII.0 - endfb80-lowtemp/endfb80-lowtemp/cross_sections.xml"
}
openmc.config['cross_sections'] = librerias["FENDL-3.2"]


def soporta_fotones(ruta_xml):
    try:
        tree = ET.parse(ruta_xml)
        for lib in tree.getroot().findall('library'):
            if lib.attrib.get('type') == 'photon':
                return True
    except Exception:
        pass
    return False


fotones_por_lib = {k: soporta_fotones(v) for k, v in librerias.items()}
USAR_FOTONES = True
print(f"[INFO] Soporte de datos de fotones en XML: {fotones_por_lib} -> photon_transport={USAR_FOTONES}")

# 2. MATERIALES BASE Y ESTRUCTURALES
# Eutéctico líquido real Pb84.3Li15.7 (estándar EU-DEMO) enriquecido al 90.0 at.% en Li-6
lipb = openmc.Material(name='LiPb_Eutectico')
lipb.add_nuclide('Li6', 0.157 * 0.90, 'ao')
lipb.add_nuclide('Li7', 0.157 * 0.10, 'ao')
lipb.add_element('Pb', 0.843, 'ao')
lipb.set_density('g/cm3', 9.6)

eurofer = openmc.Material(name='EUROFER')
eurofer.add_element('Fe', 0.91, 'wo')
eurofer.add_element('Cr', 0.09, 'wo')
eurofer.set_density('g/cm3', 7.8)

wolframio = openmc.Material(name='Wolframio')
wolframio.add_element('W', 1.0, 'ao')
wolframio.set_density('g/cm3', 19.3)

b4c = openmc.Material(name='B4C')
b4c.add_element('B', 4.0, 'ao')
b4c.add_element('C', 1.0, 'ao')
b4c.set_density('g/cm3', 2.52)

agua = openmc.Material(name='Agua')
agua.add_element('H', 2.0, 'ao')
agua.add_element('O', 1.0, 'ao')
agua.set_density('g/cm3', 1.0)

blindaje_avanzado = openmc.Material.mix_materials([b4c, agua], [0.80, 0.20], 'vo', name='Blindaje_B4C_Agua')

imante_refrigerado = openmc.Material(name='Iman_Capilar')
imante_refrigerado.add_element('Cu', 0.5, 'wo')
imante_refrigerado.add_element('Fe', 0.4, 'wo')
imante_refrigerado.add_element('O', 0.1, 'wo')
imante_refrigerado.set_density('g/cm3', 6.5)

helio = openmc.Material(name='Helio')
helio.add_element('He', 1.0, 'ao')
helio.set_density('g/cm3', 0.005)

grafito = openmc.Material(name='Grafito')
grafito.add_element('C', 1.0, 'ao')
grafito.set_density('g/cm3', 1.7)

cucrzr = openmc.Material(name='CuCrZr')
cucrzr.add_element('Cu', 0.98, 'wo')
cucrzr.add_element('Cr', 0.01, 'wo')
cucrzr.add_element('Zr', 0.01, 'wo')
cucrzr.set_density('g/cm3', 8.9)

divertor_mat = openmc.Material.mix_materials([wolframio, cucrzr, agua], [0.50, 0.30, 0.20], 'vo', name='Cassette_Divertor_Basal')
brazo_hibrido = openmc.Material.mix_materials([eurofer, grafito, helio], [0.30, 0.50, 0.20], 'vo', name='Brazo_Hibrido')
tapon_blindaje = openmc.Material.mix_materials([eurofer, blindaje_avanzado], [0.50, 0.50], 'vo', name='Tapon_Blindaje_Direccional')

mats = openmc.Materials([
    lipb, eurofer, wolframio, b4c, agua, helio,
    blindaje_avanzado, imante_refrigerado, grafito, cucrzr,
    divertor_mat, brazo_hibrido, tapon_blindaje
])
mats.export_to_xml()

colores_mat = {
    lipb: 'blue',
    eurofer: 'gray',
    wolframio: 'yellow',
    blindaje_avanzado: 'red',
    helio: 'cyan',
    grafito: 'black',
    imante_refrigerado: 'orange',
    divertor_mat: 'saddlebrown',
    brazo_hibrido: 'green',
    tapon_blindaje: 'purple'
}

# 3. GEOMETRÍA 3D CERRADA CON TAPA REPRODUCTORA SUPERIOR Y TAPONES EN PUERTOS X E Y
# Planos axiales (Z): todos los contornos exteriores en vacío real (sin espejos reflectantes)
z_min = openmc.ZPlane(z0=-150.0, boundary_type='vacuum')
z_divertor_top = openmc.ZPlane(z0=-125.0)
z_cap_inner = openmc.ZPlane(z0=125.0)     # Cavidad simétrica Z in [-125, +125] cm
z_cap_w = openmc.ZPlane(z0=125.2)         # 2 mm armadura W en techo
z_cap_eu = openmc.ZPlane(z0=127.0)        # 1.8 cm EUROFER97 en techo
z_cap_he = openmc.ZPlane(z0=130.0)        # 3.0 cm canal de He en techo
z_cap_lipb1 = openmc.ZPlane(z0=155.0)     # 25.0 cm banco superior LiPb 1
z_cap_eu_h1 = openmc.ZPlane(z0=158.0)     # 3.0 cm tabique EUROFER97 en techo
z_cap_he_h1 = openmc.ZPlane(z0=160.0)     # 2.0 cm canal He en techo
z_cap_lipb2 = openmc.ZPlane(z0=185.0)     # 25.0 cm banco superior LiPb 2 (50 cm netos LiPb)
z_max = openmc.ZPlane(z0=210.0, boundary_type='vacuum')  # 25.0 cm blindaje superior B4C+H2O

# Cilindros radiales coaxiales
r_plasma = openmc.ZCylinder(r=100.0)
r_wolframio = openmc.ZCylinder(r=100.2)
r_eurofer = openmc.ZCylinder(r=102.0)
r_helio = openmc.ZCylinder(r=105.0)

r_lipb1 = openmc.ZCylinder(r=140.0)
r_eurofer_h1 = openmc.ZCylinder(r=143.0)
r_helio_h1 = openmc.ZCylinder(r=145.0)
r_lipb2 = openmc.ZCylinder(r=180.0)
r_eurofer_h2 = openmc.ZCylinder(r=183.0)
r_helio_h2 = openmc.ZCylinder(r=185.0)
r_lipb3 = openmc.ZCylinder(r=215.0)
r_blindaje = openmc.ZCylinder(r=240.0)
r_imanes = openmc.ZCylinder(r=270.0, boundary_type='vacuum')

# Puertos ecuatoriales ortogonales (X e Y)
port1_inner = openmc.XCylinder(r=10.0)
port1_outer = openmc.XCylinder(r=15.0)
port2_inner = openmc.YCylinder(r=8.0)
port2_outer = openmc.YCylinder(r=12.0)

# Brazo híbrido ecuatorial
arm_z_min = openmc.ZPlane(z0=-10.0)
arm_z_max = openmc.ZPlane(z0=10.0)

# Planos de tapones direccionales en Puerto X (|x| in [215, 240]) y Puerto Y (|y| in [215, 240])
px_tapon1 = openmc.XPlane(x0=215.0)
px_tapon2 = openmc.XPlane(x0=240.0)
px_tapon3 = openmc.XPlane(x0=-215.0)
px_tapon4 = openmc.XPlane(x0=-240.0)

py_tapon1 = openmc.YPlane(y0=215.0)
py_tapon2 = openmc.YPlane(y0=240.0)
py_tapon3 = openmc.YPlane(y0=-215.0)
py_tapon4 = openmc.YPlane(y0=-240.0)

# --- Celdas del cuerpo cilíndrico y base ---
c_plasma = openmc.Cell(name='Plasma', fill=None, region=-r_plasma & +z_divertor_top & -z_cap_inner)
c_divertor = openmc.Cell(name='Divertor_Basal', fill=divertor_mat, region=-r_blindaje & +z_min & -z_divertor_top)

c_wolframio = openmc.Cell(name='FW_W', fill=wolframio, region=+r_plasma & -r_wolframio & +z_divertor_top & -z_cap_inner & +port1_outer & +port2_outer)
c_eurofer = openmc.Cell(name='FW_EUROFER', fill=eurofer, region=+r_wolframio & -r_eurofer & +z_divertor_top & -z_cap_eu & +port1_outer & +port2_outer)
c_helio = openmc.Cell(name='FW_Helio', fill=helio, region=+r_eurofer & -r_helio & +z_divertor_top & -z_cap_he & +port1_outer & +port2_outer)

region_manto = +z_divertor_top & -z_cap_he & +port1_outer & +port2_outer & ~(+arm_z_min & -arm_z_max)
c_lipb1 = openmc.Cell(name='LiPb_Radial_1', fill=lipb, region=+r_helio & -r_lipb1 & region_manto)
c_eurofer_h1 = openmc.Cell(name='EUROFER_H1', fill=eurofer, region=+r_lipb1 & -r_eurofer_h1 & region_manto)
c_helio_h1 = openmc.Cell(name='Helio_H1', fill=helio, region=+r_eurofer_h1 & -r_helio_h1 & region_manto)
c_lipb2 = openmc.Cell(name='LiPb_Radial_2', fill=lipb, region=+r_helio_h1 & -r_lipb2 & region_manto)
c_eurofer_h2 = openmc.Cell(name='EUROFER_H2', fill=eurofer, region=+r_lipb2 & -r_eurofer_h2 & region_manto)
c_helio_h2 = openmc.Cell(name='Helio_H2', fill=helio, region=+r_eurofer_h2 & -r_helio_h2 & region_manto)
c_lipb3 = openmc.Cell(name='LiPb_Radial_3', fill=lipb, region=+r_helio_h2 & -r_lipb3 & region_manto)

c_brazo = openmc.Cell(name='Brazo_Hibrido', fill=brazo_hibrido, region=+r_helio & -r_lipb3 & +arm_z_min & -arm_z_max & +port1_outer & +port2_outer)
c_blindaje_cell = openmc.Cell(name='Blindaje_Radial', fill=blindaje_avanzado, region=+r_lipb3 & -r_blindaje & +z_divertor_top & -z_cap_lipb2 & +port1_outer & +port2_outer)
c_imanes = openmc.Cell(name='Imanes_Superconductores', fill=imante_refrigerado, region=+r_blindaje & -r_imanes & +z_min & -z_max & +port1_outer & +port2_outer)

# --- Celdas de la tapa superior reproductora (cierre físico completo) ---
c_tapa_w = openmc.Cell(name='Tapa_W', fill=wolframio, region=-r_wolframio & +z_cap_inner & -z_cap_w)
c_tapa_eu = openmc.Cell(name='Tapa_EUROFER', fill=eurofer, region=-r_wolframio & +z_cap_w & -z_cap_eu)
c_tapa_he = openmc.Cell(name='Tapa_Helio', fill=helio, region=-r_eurofer & +z_cap_eu & -z_cap_he)
c_tapa_lipb1 = openmc.Cell(name='Tapa_LiPb_1', fill=lipb, region=-r_lipb3 & +z_cap_he & -z_cap_lipb1)
c_tapa_eu_h1 = openmc.Cell(name='Tapa_EUROFER_H1', fill=eurofer, region=-r_lipb3 & +z_cap_lipb1 & -z_cap_eu_h1)
c_tapa_he_h1 = openmc.Cell(name='Tapa_Helio_H1', fill=helio, region=-r_lipb3 & +z_cap_eu_h1 & -z_cap_he_h1)
c_tapa_lipb2 = openmc.Cell(name='Tapa_LiPb_2', fill=lipb, region=-r_lipb3 & +z_cap_he_h1 & -z_cap_lipb2)
c_tapa_blindaje = openmc.Cell(name='Tapa_Blindaje', fill=blindaje_avanzado, region=-r_blindaje & +z_cap_lipb2 & -z_max)

# --- Puertos X e Y con camisas de grafito y tapones direccionales en ambos ejes ---
c_port1_grafito = openmc.Cell(name='PortX_Grafito', fill=grafito, region=+port1_inner & -port1_outer & +r_plasma & -r_imanes & +z_divertor_top & -z_cap_inner)
c_port2_grafito = openmc.Cell(name='PortY_Grafito', fill=grafito, region=+port2_inner & -port2_outer & +r_plasma & -r_imanes & +z_divertor_top & -z_cap_inner)

c_tapon_x_pos = openmc.Cell(name='Tapon_X_Pos', fill=tapon_blindaje, region=-port1_inner & +px_tapon1 & -px_tapon2 & +z_divertor_top & -z_cap_inner)
c_tapon_x_neg = openmc.Cell(name='Tapon_X_Neg', fill=tapon_blindaje, region=-port1_inner & -px_tapon3 & +px_tapon4 & +z_divertor_top & -z_cap_inner)
c_tapon_y_pos = openmc.Cell(name='Tapon_Y_Pos', fill=tapon_blindaje, region=-port2_inner & +py_tapon1 & -py_tapon2 & +z_divertor_top & -z_cap_inner)
c_tapon_y_neg = openmc.Cell(name='Tapon_Y_Neg', fill=tapon_blindaje, region=-port2_inner & -py_tapon3 & +py_tapon4 & +z_divertor_top & -z_cap_inner)

c_port1_void = openmc.Cell(
    name='PortX_Void', fill=None,
    region=-port1_inner & +r_plasma & -r_imanes & +z_divertor_top & -z_cap_inner & ~(+px_tapon1 & -px_tapon2) & ~(+px_tapon4 & -px_tapon3)
)
c_port2_void = openmc.Cell(
    name='PortY_Void', fill=None,
    region=-port2_inner & +r_plasma & -r_imanes & +z_divertor_top & -z_cap_inner & ~(+py_tapon1 & -py_tapon2) & ~(+py_tapon4 & -py_tapon3)
)

univ = openmc.Universe(cells=[
    c_plasma, c_divertor, c_wolframio, c_eurofer, c_helio,
    c_lipb1, c_eurofer_h1, c_helio_h1,
    c_lipb2, c_eurofer_h2, c_helio_h2,
    c_lipb3, c_brazo, c_blindaje_cell, c_imanes,
    c_tapa_w, c_tapa_eu, c_tapa_he,
    c_tapa_lipb1, c_tapa_eu_h1, c_tapa_he_h1, c_tapa_lipb2, c_tapa_blindaje,
    c_port1_grafito, c_port2_grafito,
    c_tapon_x_pos, c_tapon_x_neg, c_tapon_y_pos, c_tapon_y_neg,
    c_port1_void, c_port2_void
])
openmc.Geometry(univ).export_to_xml()

# RENDERIZADO VISUAL DE LOS 3 CORTES (XY, XZ Y YZ)
ax_xy = univ.plot(origin=(0, 0, 0), width=(560, 560), basis='xy', color_by='material', colors=colores_mat)
ax_xy.set_title("Corte Ecuatorial XY (Z=0) - Modelo 29 (Tapones X e Y)", fontsize=13, fontweight='bold', pad=12)
ax_xy.figure.savefig(os.path.join(carpeta_resultados, "29_geometria_corte_xy.png"), bbox_inches='tight', dpi=300)
plt.close(ax_xy.figure)

ax_xz = univ.plot(origin=(0, 0, 30), width=(560, 400), basis='xz', color_by='material', colors=colores_mat)
ax_xz.set_title("Corte Axial XZ (Y=0) - Modelo 29 (Tapa Reproductora + Puerto X)", fontsize=13, fontweight='bold', pad=12)
ax_xz.figure.savefig(os.path.join(carpeta_resultados, "29_geometria_corte_xz.png"), bbox_inches='tight', dpi=300)
plt.close(ax_xz.figure)

ax_yz = univ.plot(origin=(0, 0, 30), width=(560, 400), basis='yz', color_by='material', colors=colores_mat)
ax_yz.set_title("Corte Axial YZ (X=0) - Modelo 29 (Tapa Reproductora + Puerto Y)", fontsize=13, fontweight='bold', pad=12)
ax_yz.figure.savefig(os.path.join(carpeta_resultados, "29_geometria_corte_yz.png"), bbox_inches='tight', dpi=300)
plt.close(ax_yz.figure)

# 4. SETTINGS
settings = openmc.Settings()
settings.run_mode = 'fixed source'
settings.photon_transport = USAR_FOTONES
settings.electron_treatment = 'led'
if MODO_PILOTO:
    settings.particles = 50000
    settings.batches = 10      # 500,000 historias por librería
else:
    settings.particles = 2000000
    settings.batches = 50      # 100,000,000 historias por librería
settings.source = openmc.IndependentSource(
    space=openmc.stats.Point((0, 0, 0)),
    energy=openmc.stats.Discrete([14.1e6], [1.0])
)
settings.export_to_xml()

# 5. TALLIES (TBR DESGLOSADO, FUGA REAL, PERFIL RADIAL NORMALIZADO Y MÉTRICAS DE IMANES)
tallies = openmc.Tallies()
f_neutron = openmc.ParticleFilter(['neutron'])

# TBR global y desglose radial vs tapa superior
t_tbr = openmc.Tally(name='TBR_Global')
t_tbr.filters = [f_neutron]
t_tbr.scores = ['(n,Xt)']
tallies.append(t_tbr)

t_tbr_radial = openmc.Tally(name='TBR_Manto_Radial')
t_tbr_radial.filters = [f_neutron, openmc.CellFilter([c_lipb1, c_lipb2, c_lipb3])]
t_tbr_radial.scores = ['(n,Xt)']
tallies.append(t_tbr_radial)

t_tbr_tapa = openmc.Tally(name='TBR_Tapa_Superior')
t_tbr_tapa.filters = [f_neutron, openmc.CellFilter([c_tapa_lipb1, c_tapa_lipb2])]
t_tbr_tapa.scores = ['(n,Xt)']
tallies.append(t_tbr_tapa)

# Multiplicación (n,2n) en LiPb
t_n2n = openmc.Tally(name='Multiplicacion_Pb')
t_n2n.filters = [f_neutron, openmc.MaterialFilter([lipb])]
t_n2n.scores = ['(n,2n)']
tallies.append(t_n2n)

# Fuga neutrónica real por cada superficie exterior de vacío
t_fuga = openmc.Tally(name='Fuga_Superficies')
t_fuga.filters = [f_neutron, openmc.SurfaceFilter([z_min, z_max, r_imanes])]
t_fuga.scores = ['current']
tallies.append(t_fuga)

# Calentamiento nuclear global en imanes y brazo híbrido (n + gamma si photon_transport=True)
t_heat_imanes = openmc.Tally(name='Calor_Imanes')
t_heat_imanes.filters = [openmc.MaterialFilter([imante_refrigerado])]
t_heat_imanes.scores = ['heating']
tallies.append(t_heat_imanes)

t_heat_brazo = openmc.Tally(name='Calor_Brazo_Hibrido')
t_heat_brazo.filters = [openmc.MaterialFilter([brazo_hibrido])]
t_heat_brazo.scores = ['heating']
tallies.append(t_heat_brazo)

# Flujo de neutrones rápidos (E > 0.1 MeV) en imanes superconductores
t_flujo_rapido_imanes = openmc.Tally(name='Flujo_Rapido_Imanes')
t_flujo_rapido_imanes.filters = [
    f_neutron,
    openmc.CellFilter([c_imanes]),
    openmc.EnergyFilter([0.1e6, 20.0e6])
]
t_flujo_rapido_imanes.scores = ['flux']
tallies.append(t_flujo_rapido_imanes)

# Malla radial en el barril cilíndrico activo (Z in [-125, +130] cm)
r_grid_manto = np.linspace(105.0, 215.0, 12)
z_grid_manto = np.array([-125.0, 130.0])
mesh_manto = openmc.CylindricalMesh(
    r_grid=r_grid_manto,
    z_grid=z_grid_manto,
    phi_grid=np.array([0.0, 2 * np.pi])
)
vols_manto_anillos = np.pi * (r_grid_manto[1:]**2 - r_grid_manto[:-1]**2) * (z_grid_manto[1] - z_grid_manto[0])

t_mesh_tbr = openmc.Tally(name='Perfil_TBR_Radial')
t_mesh_tbr.filters = [f_neutron, openmc.MeshFilter(mesh_manto)]
t_mesh_tbr.scores = ['(n,Xt)']
tallies.append(t_mesh_tbr)

t_mesh_n2n = openmc.Tally(name='Perfil_n2n_Radial')
t_mesh_n2n.filters = [f_neutron, openmc.MeshFilter(mesh_manto)]
t_mesh_n2n.scores = ['(n,2n)']
tallies.append(t_mesh_n2n)

t_mesh_heat = openmc.Tally(name='Perfil_Calor_Radial')
t_mesh_heat.filters = [openmc.MeshFilter(mesh_manto)]
t_mesh_heat.scores = ['heating']
tallies.append(t_mesh_heat)

# Malla 3D en imanes superconductores para pico local de calentamiento (mW/cm3) y flujo rápido
r_im_grid = np.array([240.0, 250.0, 270.0])
phi_im_grid = np.linspace(0.0, 2 * np.pi, 17)  # 16 sectores de 22.5°
z_im_grid = np.array([-150.0, -125.0, -30.0, 30.0, 125.0, 210.0])  # 5 bandas axiales
mesh_imanes = openmc.CylindricalMesh(r_grid=r_im_grid, phi_grid=phi_im_grid, z_grid=z_im_grid)

# Volúmenes analíticos exactos de los vóxeles (nr, nphi, nz) en cm3
vols_im_3d = (
    0.5 * (r_im_grid[1:]**2 - r_im_grid[:-1]**2)[:, None, None]
    * np.diff(phi_im_grid)[None, :, None]
    * np.diff(z_im_grid)[None, None, :]
)

# Volumen neto de la celda de imanes (anillo bruto menos los 4 pasos de puertos X e Y)
vol_imanes_neto = (
    np.pi * (270.0**2 - 240.0**2) * (210.0 - (-150.0))
    - 2.0 * np.pi * (15.0**2) * 30.0
    - 2.0 * np.pi * (12.0**2) * 30.0
)

t_mesh_im_heat = openmc.Tally(name='Mapa_Calor_Imanes')
t_mesh_im_heat.filters = [openmc.MeshFilter(mesh_imanes)]
t_mesh_im_heat.scores = ['heating']
tallies.append(t_mesh_im_heat)

t_mesh_im_flux = openmc.Tally(name='Mapa_Flujo_Rapido_Imanes')
t_mesh_im_flux.filters = [
    f_neutron,
    openmc.MeshFilter(mesh_imanes),
    openmc.EnergyFilter([0.1e6, 20.0e6])
]
t_mesh_im_flux.scores = ['flux']
tallies.append(t_mesh_im_flux)

tallies.export_to_xml()
resultados_completos = {}

# 6. BUCLE MULTILIBRERÍA
for nombre_lib, ruta_xs in librerias.items():
    print(f"\n=========================================================================")
    print(f" >>> EJECUTANDO ENSAYO 29 [{etiqueta_modo}] - {nombre_lib}")
    print(f"=========================================================================")

    for f_old in os.listdir('.'):
        if f_old.startswith('statepoint.') or f_old in ['summary.h5', 'tallies.out']:
            try:
                os.remove(f_old)
            except OSError:
                pass

    openmc.config['cross_sections'] = ruta_xs

    t_start = time.time()
    openmc.run(geometry_debug=False)
    t_end = time.time()

    archivo_sp = f'statepoint.{settings.batches}.h5'
    sp = openmc.StatePoint(archivo_sp)

    tbr_val = sp.get_tally(name='TBR_Global').mean.ravel()[0]
    tbr_std = sp.get_tally(name='TBR_Global').std_dev.ravel()[0]

    tbr_rad_val = float(np.sum(sp.get_tally(name='TBR_Manto_Radial').mean))
    tbr_rad_std = float(np.sqrt(np.sum(sp.get_tally(name='TBR_Manto_Radial').std_dev**2)))

    tbr_tapa_val = float(np.sum(sp.get_tally(name='TBR_Tapa_Superior').mean))
    tbr_tapa_std = float(np.sqrt(np.sum(sp.get_tally(name='TBR_Tapa_Superior').std_dev**2)))

    n2n_val = sp.get_tally(name='Multiplicacion_Pb').mean.ravel()[0]
    n2n_std = sp.get_tally(name='Multiplicacion_Pb').std_dev.ravel()[0]

    # Fuga neutrónica real (valor absoluto porque z_min tiene normal +z y fuga hacia -z)
    fuga_means = np.abs(sp.get_tally(name='Fuga_Superficies').mean.ravel())
    fuga_stds = sp.get_tally(name='Fuga_Superficies').std_dev.ravel()
    fuga_zmin, fuga_zmax, fuga_rad = fuga_means[0], fuga_means[1], fuga_means[2]
    fuga_total = float(np.sum(fuga_means))
    fuga_total_std = float(np.sqrt(np.sum(fuga_stds**2)))

    heat_im_val = sp.get_tally(name='Calor_Imanes').mean.ravel()[0]
    heat_im_std = sp.get_tally(name='Calor_Imanes').std_dev.ravel()[0]

    heat_brazo_val = sp.get_tally(name='Calor_Brazo_Hibrido').mean.ravel()[0]
    heat_brazo_std = sp.get_tally(name='Calor_Brazo_Hibrido').std_dev.ravel()[0]

    # Flujo rápido medio en imanes (cm/ns dividido por volumen neto -> 1/(cm2*ns))
    flujo_im_raw = sp.get_tally(name='Flujo_Rapido_Imanes').mean.ravel()[0]
    flujo_im_raw_std = sp.get_tally(name='Flujo_Rapido_Imanes').std_dev.ravel()[0]
    flujo_im_medio = flujo_im_raw / vol_imanes_neto
    flujo_im_medio_std = flujo_im_raw_std / vol_imanes_neto

    # Malla 3D de imanes: orden Fortran (r, phi, z) nativo de CylindricalMesh
    im_heat_3d = sp.get_tally(name='Mapa_Calor_Imanes').mean.ravel().reshape(vols_im_3d.shape, order='F') / vols_im_3d
    im_heat_std_3d = sp.get_tally(name='Mapa_Calor_Imanes').std_dev.ravel().reshape(vols_im_3d.shape, order='F') / vols_im_3d
    idx_pico_h = np.unravel_index(np.argmax(im_heat_3d), im_heat_3d.shape)
    pico_heat_ev_cm3 = im_heat_3d[idx_pico_h]
    pico_heat_std_cm3 = im_heat_std_3d[idx_pico_h]

    im_flux_3d = sp.get_tally(name='Mapa_Flujo_Rapido_Imanes').mean.ravel().reshape(vols_im_3d.shape, order='F') / vols_im_3d
    im_flux_std_3d = sp.get_tally(name='Mapa_Flujo_Rapido_Imanes').std_dev.ravel().reshape(vols_im_3d.shape, order='F') / vols_im_3d
    idx_pico_f = np.unravel_index(np.argmax(im_flux_3d), im_flux_3d.shape)
    pico_flux_cm2 = im_flux_3d[idx_pico_f]
    pico_flux_std_cm2 = im_flux_std_3d[idx_pico_f]

    # Perfil radial normalizado correctamente por el volumen real de cada anillo (eV / (cm3 * ns))
    r_centers = r_grid_manto[:-1] + np.diff(r_grid_manto) / 2.0
    tbr_parcial = sp.get_tally(name='Perfil_TBR_Radial').mean.ravel()[:len(r_centers)]
    n2n_parcial = sp.get_tally(name='Perfil_n2n_Radial').mean.ravel()[:len(r_centers)]
    calor_anillo_ev = sp.get_tally(name='Perfil_Calor_Radial').mean.ravel()[:len(r_centers)]
    calor_vol_ev_cm3 = calor_anillo_ev / vols_manto_anillos

    resultados_completos[nombre_lib] = {
        'tbr': tbr_val, 'tbr_std': tbr_std,
        'tbr_radial': tbr_rad_val, 'tbr_tapa': tbr_tapa_val,
        'n2n': n2n_val, 'n2n_std': n2n_std,
        'fuga_total': fuga_total, 'fuga_std': fuga_total_std,
        'calor_imanes': heat_im_val, 'pico_heat_ev_cm3': pico_heat_ev_cm3,
        'r_centers': r_centers, 'tbr_parcial': tbr_parcial,
        'n2n_parcial': n2n_parcial, 'calor_vol_ev_cm3': calor_vol_ev_cm3
    }

    lib_slug = nombre_lib.lower().replace(".", "").replace("-", "")
    sufijo = "piloto" if MODO_PILOTO else "produccion"
    nombre_txt = os.path.join(carpeta_resultados, f"29_resultado_{sufijo}_{lib_slug}.txt")

    with open(nombre_txt, "w") as f:
        f.write("=========================================================================\n")
        f.write(f" REPORTE ENSAYO 29 [{etiqueta_modo}] - [{nombre_lib}]\n")
        f.write(f" Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Tiempo: {t_end - t_start:.1f} s\n")
        f.write(f" Estequiometría: Pb84.3Li15.7 (90% Li-6) | photon_transport={USAR_FOTONES}\n")
        f.write("=========================================================================\n")
        f.write(f" -> TBR Global:                      {tbr_val:.5f} +/- {tbr_std:.5f}\n")
        f.write(f"    - Contribución Manto Radial:     {tbr_rad_val:.5f} +/- {tbr_rad_std:.5f}\n")
        f.write(f"    - Contribución Tapa Superior:    {tbr_tapa_val:.5f} +/- {tbr_tapa_std:.5f}\n")
        f.write(f" -> Multiplicación Pb Global (n,2n): {n2n_val:.5f} +/- {n2n_std:.5f}\n")
        f.write(f" -> Fuga Neutrónica Total (real):    {fuga_total:.5f} +/- {fuga_total_std:.5f}\n")
        f.write(f"    - Base (Divertor, z=-150 cm):    {fuga_zmin:.5f} +/- {fuga_stds[0]:.5f}\n")
        f.write(f"    - Techo (Tapa, z=+210 cm):       {fuga_zmax:.5f} +/- {fuga_stds[1]:.5f}\n")
        f.write(f"    - Periferia Radial (r=270 cm):   {fuga_rad:.5f} +/- {fuga_stds[2]:.5f}\n")
        f.write(f" -> Calor Brazo Híbrido:             {heat_brazo_val:.4e} +/- {heat_brazo_std:.4e} eV/ns\n")
        f.write(f" -> Calor Global Imanes:             {heat_im_val:.4e} +/- {heat_im_std:.4e} eV/ns\n")
        f.write(f" -> Calor Pico Local Imanes:         {pico_heat_ev_cm3:.4e} +/- {pico_heat_std_cm3:.4e} eV/(cm3*ns)\n")
        f.write(f"    (Vóxel pico r={r_im_grid[idx_pico_h[0]]:.0f}-{r_im_grid[idx_pico_h[0]+1]:.0f} cm, "
                f"phi={np.degrees(phi_im_grid[idx_pico_h[1]]):.1f}-{np.degrees(phi_im_grid[idx_pico_h[1]+1]):.1f}°, "
                f"z={z_im_grid[idx_pico_h[2]]:.0f}-{z_im_grid[idx_pico_h[2]+1]:.0f} cm)\n")
        f.write(f" -> Flujo Rápido Medio (>0.1 MeV):   {flujo_im_medio:.4e} +/- {flujo_im_medio_std:.4e} n/(cm2*ns)\n")
        f.write(f" -> Flujo Rápido Pico (>0.1 MeV):    {pico_flux_cm2:.4e} +/- {pico_flux_std_cm2:.4e} n/(cm2*ns)\n")
        f.write("-------------------------------------------------------------------------\n")
        f.write(" ESCALADO DE INGENIERÍA EN IMANES SUPERCONDUCTORES:\n")
        for p_mw in POTENCIAS_REF_MW:
            s_n = (p_mw * 1e6) / E_FUSION_DT_J  # neutrones/s
            q_tot_kw = heat_im_val * EV_TO_J * s_n / 1e3
            q_med_mw_cm3 = (heat_im_val / vol_imanes_neto) * EV_TO_J * s_n * 1e3
            q_pico_mw_cm3 = pico_heat_ev_cm3 * EV_TO_J * s_n * 1e3
            phi_med = flujo_im_medio * s_n
            phi_pico = pico_flux_cm2 * s_n
            f.write(f"  [P_fus = {p_mw:5.0f} MW | S_n = {s_n:.3e} n/s]\n")
            f.write(f"    * Calor total imanes:      {q_tot_kw:.3f} kW\n")
            f.write(f"    * Densidad media imanes:   {q_med_mw_cm3:.4f} mW/cm3\n")
            f.write(f"    * Densidad PICO imanes:    {q_pico_mw_cm3:.4f} mW/cm3\n")
            f.write(f"    * Flujo rápido medio:      {phi_med:.3e} n/(cm2*s)\n")
            f.write(f"    * Flujo rápido PICO:       {phi_pico:.3e} n/(cm2*s)\n")
        f.write("-------------------------------------------------------------------------\n")
        f.write(" DISTRIBUCIÓN RADIAL BARRIL ACTIVO (Z in [-125, +130] cm):\n")
        f.write(" Radio (cm)  | TBR Parcial    | n,2n Parcial   | Calor Vol (eV/cm3/ns)\n")
        f.write("-------------------------------------------------------------------------\n")
        for rc, tp, np_val, cp in zip(r_centers, tbr_parcial, n2n_parcial, calor_vol_ev_cm3):
            f.write(f" {rc:<11.1f} | {tp:<14.6f} | {np_val:<14.6f} | {cp:<14.4e}\n")
        f.write("=========================================================================\n")

    print(f" -> [{nombre_lib}] TBR={tbr_val:.5f} (Radial={tbr_rad_val:.5f} + Tapa={tbr_tapa_val:.5f}) | "
          f"Pb(n,2n)={n2n_val:.5f} | Fuga={fuga_total:.5f} | Calor Imanes={heat_im_val:.3e} eV/ns")

    # Gráficas radiales por librería
    plt.figure(figsize=(9, 5.5), dpi=300)
    plt.plot(r_centers, tbr_parcial, marker='o', color='#0b3c5d', linewidth=2.5, label=f"TBR Parcial ({nombre_lib})")
    plt.title(f"Perfil Radial TBR - Ensayo 29 ({nombre_lib})", fontsize=13, fontweight='bold')
    plt.xlabel("Radio (cm)", fontsize=11)
    plt.ylabel("Tasa de Producción de Tritio", fontsize=11)
    plt.grid(True, linestyle='--', alpha=0.6)
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(carpeta_resultados, f"29_curva_tbr_radial_{sufijo}_{lib_slug}.png"), bbox_inches='tight')
    plt.close()

    fig, ax1 = plt.subplots(figsize=(9, 5.5), dpi=300)
    ax1.plot(r_centers, n2n_parcial, marker='s', color='#1d2731', linewidth=2, label="n,2n Parcial")
    ax1.set_xlabel("Radio (cm)", fontsize=11)
    ax1.set_ylabel("Multiplicación Pb(n,2n) Parcial", color='#1d2731', fontsize=11)
    ax1.grid(True, linestyle='--', alpha=0.5)

    ax2 = ax1.twinx()
    ax2.plot(r_centers, calor_vol_ev_cm3, marker='^', color='#c70039', linewidth=2, linestyle='--', label="Calor Volumétrico")
    ax2.set_ylabel("Calor Volumétrico (eV / cm3 / ns)", color='#c70039', fontsize=11)
    ax2.set_yscale('log')

    plt.title(f"Distribución Radial n,2n y Térmica - Ensayo 29 ({nombre_lib})", fontsize=13, fontweight='bold')
    plt.tight_layout()
    plt.savefig(os.path.join(carpeta_resultados, f"29_curva_n2n_calor_radial_{sufijo}_{lib_slug}.png"), bbox_inches='tight')
    plt.close()

# Gráfica comparativa de TBR global por librería
plt.figure(figsize=(8, 5.5), dpi=300)
libs = list(resultados_completos.keys())
tbr_vals = [resultados_completos[l]['tbr'] for l in libs]
tbr_stds = [resultados_completos[l]['tbr_std'] for l in libs]
plt.bar(libs, tbr_vals, yerr=tbr_stds, capsize=5, color=['#4682b4', '#e67e22'], alpha=0.85, edgecolor='black')
plt.axhline(y=1.15, color='r', linestyle='--', linewidth=2, label='Límite Autosuficiencia (1.15)')
plt.title(f"TBR Global por Librería - Ensayo 29 [{etiqueta_modo}]", fontsize=13, fontweight='bold')
plt.ylabel("TBR Global", fontsize=11)
plt.ylim(0, max(tbr_vals) * 1.2)
plt.grid(axis='y', linestyle='--', alpha=0.6)
plt.legend()
plt.tight_layout()
plt.savefig(os.path.join(carpeta_resultados, f"29_TBR_Comparativa_{sufijo}.png"), bbox_inches='tight')
plt.close()

print(f"\n[ENSAYO 29 ({etiqueta_modo}) COMPLETADO]. Resultados en: {carpeta_resultados}\n")