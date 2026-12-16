import os
import time
import openmc
import matplotlib.pyplot as plt
import numpy as np
from datetime import datetime

# =============================================================================
# CONFIGURACIÓN DE EJECUCIÓN — ENSAYO 30 (BLINDAJE GAMMA WC + TBR OPTIMIZADO)
# =============================================================================
MODO_PILOTO = False  # True: 500k historias/lib (~30 s) | False: 100M historias/lib
USAR_FOTONES = True

POTENCIAS_REF_MW = [100.0, 500.0]
E_FUSION_DT_J = 17.58e6 * 1.602176634e-19
EV_TO_J = 1.602176634e-19

etiqueta_modo = "PILOTO (500k)" if MODO_PILOTO else "PRODUCCIÓN (100M)"
print(f"[INFO] Iniciando Ensayo 30 [{etiqueta_modo}]: Escudo WC+H2O + Collarines Puertos + TBR Optimizado...")

carpeta_resultados = "/run/media/tato/unadetres/e-Lab_GenTechnionB/2ª PARTE GenTechnionB/Resultados_30"
os.makedirs(carpeta_resultados, exist_ok=True)

# 1. RUTAS DE LIBRERÍAS (FENDL-3.2 CON FOTONES ENDF/B-VIII.0 + ENDF/B-VIII.0)
librerias = {
    "FENDL-3.2": "/run/media/tato/unadetres/e-Lab_GenTechnionB/2ª PARTE GenTechnionB/Librerias FENDL 3-ENDF B8/cross_sections_fendl32_photon_endfb8.xml",
    "ENDF-B-VIII.0": "/run/media/tato/unadetres/e-Lab_GenTechnionB/2ª PARTE GenTechnionB/Librerias FENDL 3-ENDF B8/ENDF-B VIII.0 - endfb80-lowtemp/endfb80-lowtemp/cross_sections.xml"
}
openmc.config['cross_sections'] = librerias["FENDL-3.2"]

# 2. MATERIALES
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

wc = openmc.Material(name='WC')
wc.add_element('W', 1.0, 'ao')
wc.add_element('C', 1.0, 'ao')
wc.set_density('g/cm3', 15.63)

agua = openmc.Material(name='Agua')
agua.add_element('H', 2.0, 'ao')
agua.add_element('O', 1.0, 'ao')
agua.set_density('g/cm3', 1.0)

blindaje_avanzado = openmc.Material.mix_materials([b4c, agua], [0.80, 0.20], 'vo', name='Blindaje_B4C_Agua')
blindaje_gamma_wc = openmc.Material.mix_materials([wc, agua], [0.80, 0.20], 'vo', name='Blindaje_Gamma_WC_Agua')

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
tapon_blindaje = openmc.Material.mix_materials([eurofer, blindaje_avanzado], [0.50, 0.50], 'vo', name='Tapon_Neutronico')

mats = openmc.Materials([
    lipb, eurofer, wolframio, b4c, wc, agua, helio,
    blindaje_avanzado, blindaje_gamma_wc, imante_refrigerado,
    grafito, cucrzr, divertor_mat, brazo_hibrido, tapon_blindaje
])
mats.export_to_xml()

colores_mat = {
    lipb: 'blue',
    eurofer: 'gray',
    wolframio: 'yellow',
    blindaje_avanzado: 'red',
    blindaje_gamma_wc: 'magenta',
    helio: 'cyan',
    grafito: 'black',
    imante_refrigerado: 'orange',
    divertor_mat: 'saddlebrown',
    brazo_hibrido: 'green',
    tapon_blindaje: 'purple'
}

# 3. GEOMETRÍA 3D CERRADA (SIN SOLAPAMIENTOS NI HUECOS)
z_min = openmc.ZPlane(z0=-150.0, boundary_type='vacuum')
z_divertor_top = openmc.ZPlane(z0=-125.0)
z_cap_inner = openmc.ZPlane(z0=125.0)
z_cap_w = openmc.ZPlane(z0=125.2)
z_cap_eu = openmc.ZPlane(z0=127.0)
z_cap_he = openmc.ZPlane(z0=130.0)
z_cap_lipb1 = openmc.ZPlane(z0=160.0)     # 30 cm LiPb banco superior 1
z_cap_eu_h1 = openmc.ZPlane(z0=161.5)     # 1.5 cm EUROFER
z_cap_he_h1 = openmc.ZPlane(z0=163.0)     # 1.5 cm He
z_cap_lipb2 = openmc.ZPlane(z0=193.0)     # 30 cm LiPb banco superior 2 (60 cm netos)
z_cap_sh_n = openmc.ZPlane(z0=208.0)      # 15 cm B4C+H2O superior
z_max = openmc.ZPlane(z0=218.0, boundary_type='vacuum')  # 10 cm WC+H2O superior

# Cilindros radiales (104 cm netos de LiPb + 15 cm B4C/H2O + 10 cm WC/H2O)
r_plasma = openmc.ZCylinder(r=100.0)
r_wolframio = openmc.ZCylinder(r=100.2)
r_eurofer = openmc.ZCylinder(r=102.0)
r_helio = openmc.ZCylinder(r=105.0)

r_lipb1 = openmc.ZCylinder(r=141.0)
r_eurofer_h1 = openmc.ZCylinder(r=142.5)
r_helio_h1 = openmc.ZCylinder(r=144.0)
r_lipb2 = openmc.ZCylinder(r=180.0)
r_eurofer_h2 = openmc.ZCylinder(r=181.5)
r_helio_h2 = openmc.ZCylinder(r=183.0)
r_lipb3 = openmc.ZCylinder(r=215.0)
r_blindaje_n = openmc.ZCylinder(r=230.0)
r_blindaje = openmc.ZCylinder(r=240.0)
r_imanes = openmc.ZCylinder(r=270.0, boundary_type='vacuum')

# Puertos ecuatoriales X e Y
port1_inner = openmc.XCylinder(r=10.0)
port1_outer = openmc.XCylinder(r=15.0)
port2_inner = openmc.YCylinder(r=8.0)
port2_outer = openmc.YCylinder(r=12.0)

# Brazo híbrido desplazado fuera del plano ecuatorial (z in [-110, -95] cm)
arm_z_min = openmc.ZPlane(z0=-110.0)
arm_z_max = openmc.ZPlane(z0=-95.0)

# --- Cuerpo cilíndrico y base ---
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
c_blindaje_n = openmc.Cell(name='Blindaje_Radial_Neutron', fill=blindaje_avanzado, region=+r_lipb3 & -r_blindaje_n & +z_divertor_top & -z_cap_lipb2 & +port1_outer & +port2_outer)
c_blindaje_g = openmc.Cell(name='Blindaje_Radial_Gamma_WC', fill=blindaje_gamma_wc, region=+r_blindaje_n & -r_blindaje & +z_divertor_top & -z_cap_sh_n & +port1_outer & +port2_outer)
c_imanes = openmc.Cell(name='Imanes_Superconductores', fill=imante_refrigerado, region=+r_blindaje & -r_imanes & +z_min & -z_max & +port1_outer & +port2_outer)

# --- Tapa superior reproductora y blindaje bi-capa ---
c_tapa_w = openmc.Cell(name='Tapa_W', fill=wolframio, region=-r_wolframio & +z_cap_inner & -z_cap_w)
c_tapa_eu = openmc.Cell(name='Tapa_EUROFER', fill=eurofer, region=-r_wolframio & +z_cap_w & -z_cap_eu)
c_tapa_he = openmc.Cell(name='Tapa_Helio', fill=helio, region=-r_eurofer & +z_cap_eu & -z_cap_he)
c_tapa_lipb1 = openmc.Cell(name='Tapa_LiPb_1', fill=lipb, region=-r_lipb3 & +z_cap_he & -z_cap_lipb1)
c_tapa_eu_h1 = openmc.Cell(name='Tapa_EUROFER_H1', fill=eurofer, region=-r_lipb3 & +z_cap_lipb1 & -z_cap_eu_h1)
c_tapa_he_h1 = openmc.Cell(name='Tapa_Helio_H1', fill=helio, region=-r_lipb3 & +z_cap_eu_h1 & -z_cap_he_h1)
c_tapa_lipb2 = openmc.Cell(name='Tapa_LiPb_2', fill=lipb, region=-r_lipb3 & +z_cap_he_h1 & -z_cap_lipb2)
c_tapa_blindaje_n = openmc.Cell(name='Tapa_Blindaje_Neutron', fill=blindaje_avanzado, region=-r_blindaje_n & +z_cap_lipb2 & -z_cap_sh_n)
c_tapa_blindaje_g = openmc.Cell(name='Tapa_Blindaje_Gamma_WC', fill=blindaje_gamma_wc, region=-r_blindaje & +z_cap_sh_n & -z_max)

# --- Puertos X e Y: grafito solo hasta r=215 cm, collarín WC de r=215 a 270 cm, tapones bi-capa ---
c_port1_grafito = openmc.Cell(name='PortX_Grafito', fill=grafito, region=+port1_inner & -port1_outer & +r_plasma & -r_helio_h1 & +z_divertor_top & -z_cap_inner)
c_port1_collar_wc = openmc.Cell(name='PortX_Collar_WC', fill=blindaje_gamma_wc, region=+port1_inner & -port1_outer & +r_helio_h1 & -r_imanes & +z_divertor_top & -z_cap_inner)

c_port2_grafito = openmc.Cell(name='PortY_Grafito', fill=grafito, region=+port2_inner & -port2_outer & +r_plasma & -r_helio_h1 & +z_divertor_top & -z_cap_inner)
c_port2_collar_wc = openmc.Cell(name='PortY_Collar_WC', fill=blindaje_gamma_wc, region=+port2_inner & -port2_outer & +r_helio_h1 & -r_imanes & +z_divertor_top & -z_cap_inner)

c_port1_void_in = openmc.Cell(name='PortX_Void_In', fill=None, region=-port1_inner & +r_plasma & -r_helio_h1 & +z_divertor_top & -z_cap_inner)
c_tapon_x_n = openmc.Cell(name='Tapon_X_Neutron', fill=tapon_blindaje, region=-port1_inner & +r_helio_h1 & -r_blindaje_n & +z_divertor_top & -z_cap_inner)
c_tapon_x_g = openmc.Cell(name='Tapon_X_Gamma_WC', fill=blindaje_gamma_wc, region=-port1_inner & +r_blindaje_n & -r_blindaje & +z_divertor_top & -z_cap_inner)
c_port1_void_out = openmc.Cell(name='PortX_Void_Out', fill=blindaje_gamma_wc, region=-port1_inner & +r_blindaje & -r_imanes & +z_divertor_top & -z_cap_inner)

c_port2_void_in = openmc.Cell(name='PortY_Void_In', fill=None, region=-port2_inner & +r_plasma & -r_helio_h1 & +z_divertor_top & -z_cap_inner)
c_tapon_y_n = openmc.Cell(name='Tapon_Y_Neutron', fill=tapon_blindaje, region=-port2_inner & +r_helio_h1 & -r_blindaje_n & +z_divertor_top & -z_cap_inner)
c_tapon_y_g = openmc.Cell(name='Tapon_Y_Gamma_WC', fill=blindaje_gamma_wc, region=-port2_inner & +r_blindaje_n & -r_blindaje & +z_divertor_top & -z_cap_inner)
c_port2_void_out = openmc.Cell(name='PortY_Void_Out', fill=blindaje_gamma_wc, region=-port2_inner & +r_blindaje & -r_imanes & +z_divertor_top & -z_cap_inner)

univ = openmc.Universe(cells=[
    c_plasma, c_divertor, c_wolframio, c_eurofer, c_helio,
    c_lipb1, c_eurofer_h1, c_helio_h1,
    c_lipb2, c_eurofer_h2, c_helio_h2,
    c_lipb3, c_brazo, c_blindaje_n, c_blindaje_g, c_imanes,
    c_tapa_w, c_tapa_eu, c_tapa_he,
    c_tapa_lipb1, c_tapa_eu_h1, c_tapa_he_h1, c_tapa_lipb2,
    c_tapa_blindaje_n, c_tapa_blindaje_g,
    c_port1_grafito, c_port1_collar_wc, c_port2_grafito, c_port2_collar_wc,
    c_port1_void_in, c_tapon_x_n, c_tapon_x_g, c_port1_void_out,
    c_port2_void_in, c_tapon_y_n, c_tapon_y_g, c_port2_void_out
])
openmc.Geometry(univ).export_to_xml()

# CORTES GEOMÉTRICOS XY, XZ Y YZ
ax_xy = univ.plot(origin=(0, 0, 0), width=(560, 560), basis='xy', color_by='material', colors=colores_mat)
ax_xy.set_title("Corte Ecuatorial XY (Z=0) - Modelo 30 (Escudo WC + Collarines)", fontsize=12, fontweight='bold', pad=12)
ax_xy.figure.savefig(os.path.join(carpeta_resultados, "30_geometria_corte_xy.png"), bbox_inches='tight', dpi=300)
plt.close(ax_xy.figure)

ax_xz = univ.plot(origin=(0, 0, 34), width=(560, 410), basis='xz', color_by='material', colors=colores_mat)
ax_xz.set_title("Corte Axial XZ (Y=0) - Modelo 30 (Tapa 60cm + Escudo WC + Puerto X)", fontsize=12, fontweight='bold', pad=12)
ax_xz.figure.savefig(os.path.join(carpeta_resultados, "30_geometria_corte_xz.png"), bbox_inches='tight', dpi=300)
plt.close(ax_xz.figure)

ax_yz = univ.plot(origin=(0, 0, 34), width=(560, 410), basis='yz', color_by='material', colors=colores_mat)
ax_yz.set_title("Corte Axial YZ (X=0) - Modelo 30 (Tapa 60cm + Escudo WC + Puerto Y)", fontsize=12, fontweight='bold', pad=12)
ax_yz.figure.savefig(os.path.join(carpeta_resultados, "30_geometria_corte_yz.png"), bbox_inches='tight', dpi=300)
plt.close(ax_yz.figure)

# 4. SETTINGS
settings = openmc.Settings()
settings.run_mode = 'fixed source'
settings.photon_transport = USAR_FOTONES
settings.electron_treatment = 'led'
if MODO_PILOTO:
    settings.particles = 50000
    settings.batches = 10
else:
    settings.particles = 2000000
    settings.batches = 50
settings.source = openmc.IndependentSource(
    space=openmc.stats.Point((0, 0, 0)),
    energy=openmc.stats.Discrete([14.1e6], [1.0])
)
settings.export_to_xml()

# 5. TALLIES (FILTRADO LIMPIO EN LiPb Y EN IMANES)
tallies = openmc.Tallies()
f_neutron = openmc.ParticleFilter(['neutron'])

t_tbr = openmc.Tally(name='TBR_Global')
t_tbr.filters = [f_neutron, openmc.MaterialFilter([lipb])]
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

t_n2n = openmc.Tally(name='Multiplicacion_Pb')
t_n2n.filters = [f_neutron, openmc.MaterialFilter([lipb])]
t_n2n.scores = ['(n,2n)']
tallies.append(t_n2n)

t_fuga = openmc.Tally(name='Fuga_Superficies')
t_fuga.filters = [f_neutron, openmc.SurfaceFilter([z_min, z_max, r_imanes])]
t_fuga.scores = ['current']
tallies.append(t_fuga)

t_heat_imanes = openmc.Tally(name='Calor_Imanes')
t_heat_imanes.filters = [openmc.CellFilter([c_imanes])]
t_heat_imanes.scores = ['heating']
tallies.append(t_heat_imanes)

t_heat_brazo = openmc.Tally(name='Calor_Brazo_Hibrido')
t_heat_brazo.filters = [openmc.CellFilter([c_brazo])]
t_heat_brazo.scores = ['heating']
tallies.append(t_heat_brazo)

t_flujo_rapido_imanes = openmc.Tally(name='Flujo_Rapido_Imanes')
t_flujo_rapido_imanes.filters = [f_neutron, openmc.CellFilter([c_imanes]), openmc.EnergyFilter([0.1e6, 20.0e6])]
t_flujo_rapido_imanes.scores = ['flux']
tallies.append(t_flujo_rapido_imanes)

r_grid_manto = np.linspace(105.0, 215.0, 12)
z_grid_manto = np.array([-125.0, 130.0])
mesh_manto = openmc.CylindricalMesh(r_grid=r_grid_manto, z_grid=z_grid_manto, phi_grid=np.array([0.0, 2 * np.pi]))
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

# Malla 3D filtrada estrictamente sobre la celda c_imanes (excluye collarines de puertos)
r_im_grid = np.array([240.0, 250.0, 270.0])
phi_im_grid = np.linspace(0.0, 2 * np.pi, 17)
z_im_grid = np.array([-150.0, -125.0, -30.0, 30.0, 125.0, 218.0])
mesh_imanes = openmc.CylindricalMesh(r_grid=r_im_grid, phi_grid=phi_im_grid, z_grid=z_im_grid)

vols_im_3d = (
    0.5 * (r_im_grid[1:]**2 - r_im_grid[:-1]**2)[:, None, None]
    * np.diff(phi_im_grid)[None, :, None]
    * np.diff(z_im_grid)[None, None, :]
)
vol_imanes_neto = (
    np.pi * (270.0**2 - 240.0**2) * (218.0 - (-150.0))
    - 2.0 * np.pi * (15.0**2) * 30.0
    - 2.0 * np.pi * (12.0**2) * 30.0
)

t_mesh_im_heat = openmc.Tally(name='Mapa_Calor_Imanes')
t_mesh_im_heat.filters = [openmc.CellFilter([c_imanes]), openmc.MeshFilter(mesh_imanes)]
t_mesh_im_heat.scores = ['heating']
tallies.append(t_mesh_im_heat)

t_mesh_im_flux = openmc.Tally(name='Mapa_Flujo_Rapido_Imanes')
t_mesh_im_flux.filters = [f_neutron, openmc.CellFilter([c_imanes]), openmc.MeshFilter(mesh_imanes), openmc.EnergyFilter([0.1e6, 20.0e6])]
t_mesh_im_flux.scores = ['flux']
tallies.append(t_mesh_im_flux)

tallies.export_to_xml()
resultados_completos = {}

# 6. BUCLE MULTILIBRERÍA
for nombre_lib, ruta_xs in librerias.items():
    print(f"\n=========================================================================")
    print(f" >>> EJECUTANDO ENSAYO 30 [{etiqueta_modo}] - {nombre_lib}")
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

    sp = openmc.StatePoint(f'statepoint.{settings.batches}.h5')

    tbr_val = float(sp.get_tally(name='TBR_Global').mean.ravel()[0])
    tbr_std = float(sp.get_tally(name='TBR_Global').std_dev.ravel()[0])

    tbr_rad_val = float(np.sum(sp.get_tally(name='TBR_Manto_Radial').mean))
    tbr_rad_std = float(np.sqrt(np.sum(sp.get_tally(name='TBR_Manto_Radial').std_dev**2)))

    tbr_tapa_val = float(np.sum(sp.get_tally(name='TBR_Tapa_Superior').mean))
    tbr_tapa_std = float(np.sqrt(np.sum(sp.get_tally(name='TBR_Tapa_Superior').std_dev**2)))

    n2n_val = float(sp.get_tally(name='Multiplicacion_Pb').mean.ravel()[0])
    n2n_std = float(sp.get_tally(name='Multiplicacion_Pb').std_dev.ravel()[0])

    fuga_means = np.abs(sp.get_tally(name='Fuga_Superficies').mean.ravel())
    fuga_stds = sp.get_tally(name='Fuga_Superficies').std_dev.ravel()
    fuga_zmin, fuga_zmax, fuga_rad = fuga_means[0], fuga_means[1], fuga_means[2]
    fuga_total = float(np.sum(fuga_means))
    fuga_total_std = float(np.sqrt(np.sum(fuga_stds**2)))

    heat_im_val = float(sp.get_tally(name='Calor_Imanes').mean.ravel()[0])
    heat_im_std = float(sp.get_tally(name='Calor_Imanes').std_dev.ravel()[0])

    heat_brazo_val = float(sp.get_tally(name='Calor_Brazo_Hibrido').mean.ravel()[0])
    heat_brazo_std = float(sp.get_tally(name='Calor_Brazo_Hibrido').std_dev.ravel()[0])

    flujo_im_medio = float(sp.get_tally(name='Flujo_Rapido_Imanes').mean.ravel()[0]) / vol_imanes_neto
    flujo_im_medio_std = float(sp.get_tally(name='Flujo_Rapido_Imanes').std_dev.ravel()[0]) / vol_imanes_neto

    im_heat_3d = sp.get_tally(name='Mapa_Calor_Imanes').mean.ravel().reshape(vols_im_3d.shape, order='F') / vols_im_3d
    im_heat_std_3d = sp.get_tally(name='Mapa_Calor_Imanes').std_dev.ravel().reshape(vols_im_3d.shape, order='F') / vols_im_3d
    idx_pico_h = np.unravel_index(np.argmax(im_heat_3d), im_heat_3d.shape)
    pico_heat_ev_cm3 = float(im_heat_3d[idx_pico_h])
    pico_heat_std_cm3 = float(im_heat_std_3d[idx_pico_h])

    im_flux_3d = sp.get_tally(name='Mapa_Flujo_Rapido_Imanes').mean.ravel().reshape(vols_im_3d.shape, order='F') / vols_im_3d
    im_flux_std_3d = sp.get_tally(name='Mapa_Flujo_Rapido_Imanes').std_dev.ravel().reshape(vols_im_3d.shape, order='F') / vols_im_3d
    idx_pico_f = np.unravel_index(np.argmax(im_flux_3d), im_flux_3d.shape)
    pico_flux_cm2 = float(im_flux_3d[idx_pico_f])
    pico_flux_std_cm2 = float(im_flux_std_3d[idx_pico_f])

    r_centers = r_grid_manto[:-1] + np.diff(r_grid_manto) / 2.0
    tbr_parcial = sp.get_tally(name='Perfil_TBR_Radial').mean.ravel()[:len(r_centers)]
    n2n_parcial = sp.get_tally(name='Perfil_n2n_Radial').mean.ravel()[:len(r_centers)]
    calor_vol_ev_cm3 = sp.get_tally(name='Perfil_Calor_Radial').mean.ravel()[:len(r_centers)] / vols_manto_anillos

    resultados_completos[nombre_lib] = {'tbr': tbr_val, 'tbr_std': tbr_std}

    lib_slug = nombre_lib.lower().replace(".", "").replace("-", "")
    sufijo = "piloto" if MODO_PILOTO else "produccion"
    nombre_txt = os.path.join(carpeta_resultados, f"30_resultado_{sufijo}_{lib_slug}.txt")

    with open(nombre_txt, "w") as f:
        f.write("=========================================================================\n")
        f.write(f" REPORTE ENSAYO 30 [{etiqueta_modo}] - [{nombre_lib}]\n")
        f.write(f" Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Tiempo: {t_end - t_start:.1f} s\n")
        f.write(f" Estequiometría: Pb84.3Li15.7 (90% Li-6) | Escudo 15cm B4C+H2O / 10cm WC+H2O | n+gamma\n")
        f.write("=========================================================================\n")
        f.write(f" -> TBR Global (LiPb):               {tbr_val:.5f} +/- {tbr_std:.5f}\n")
        f.write(f"    - Contribución Manto Radial:     {tbr_rad_val:.5f} +/- {tbr_rad_std:.5f}\n")
        f.write(f"    - Contribución Tapa Superior:    {tbr_tapa_val:.5f} +/- {tbr_tapa_std:.5f}\n")
        f.write(f" -> Multiplicación Pb Global (n,2n): {n2n_val:.5f} +/- {n2n_std:.5f}\n")
        f.write(f" -> Fuga Neutrónica Total (real):    {fuga_total:.5f} +/- {fuga_total_std:.5f}\n")
        f.write(f"    - Base (Divertor, z=-150 cm):    {fuga_zmin:.5f} +/- {fuga_stds[0]:.5f}\n")
        f.write(f"    - Techo (Tapa, z=+218 cm):       {fuga_zmax:.5f} +/- {fuga_stds[1]:.5f}\n")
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
            s_n = (p_mw * 1e6) / E_FUSION_DT_J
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

    plt.figure(figsize=(9, 5.5), dpi=300)
    plt.plot(r_centers, tbr_parcial, marker='o', color='#0b3c5d', linewidth=2.5, label=f"TBR Parcial ({nombre_lib})")
    plt.title(f"Perfil Radial TBR - Ensayo 30 ({nombre_lib})", fontsize=13, fontweight='bold')
    plt.xlabel("Radio (cm)", fontsize=11)
    plt.ylabel("Tasa de Producción de Tritio", fontsize=11)
    plt.grid(True, linestyle='--', alpha=0.6)
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(carpeta_resultados, f"30_curva_tbr_radial_{sufijo}_{lib_slug}.png"), bbox_inches='tight')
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
    plt.title(f"Distribución Radial n,2n y Térmica - Ensayo 30 ({nombre_lib})", fontsize=13, fontweight='bold')
    plt.tight_layout()
    plt.savefig(os.path.join(carpeta_resultados, f"30_curva_n2n_calor_radial_{sufijo}_{lib_slug}.png"), bbox_inches='tight')
    plt.close()

plt.figure(figsize=(8, 5.5), dpi=300)
libs = list(resultados_completos.keys())
tbr_vals = [resultados_completos[l]['tbr'] for l in libs]
tbr_stds = [resultados_completos[l]['tbr_std'] for l in libs]
plt.bar(libs, tbr_vals, yerr=tbr_stds, capsize=5, color=['#4682b4', '#e67e22'], alpha=0.85, edgecolor='black')
plt.axhline(y=1.15, color='r', linestyle='--', linewidth=2, label='Límite Autosuficiencia (1.15)')
plt.title(f"TBR Global por Librería - Ensayo 30 [{etiqueta_modo}]", fontsize=13, fontweight='bold')
plt.ylabel("TBR Global", fontsize=11)
plt.ylim(0, max(tbr_vals) * 1.2)
plt.grid(axis='y', linestyle='--', alpha=0.6)
plt.legend()
plt.tight_layout()
plt.savefig(os.path.join(carpeta_resultados, f"30_TBR_Comparativa_{sufijo}.png"), bbox_inches='tight')
plt.close()

print(f"\n[ENSAYO 30 ({etiqueta_modo}) COMPLETADO]. Resultados en: {carpeta_resultados}\n")
