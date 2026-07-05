
from typing import List, Any, Union

import sys
import numpy as np
import random
import string
import pandas as pd
import time
import pickle
import xlrd
import xlwt
import csv
import math
import matplotlib.pyplot as plt
from matplotlib.pyplot import MultipleLocator
import gurobipy as gp
from gurobipy import GRB
from itertools import islice

def mat_multi(mat_a,mi):
    temp = np.dot(mat_a,mat_a)
    if mi == 2:
        return temp
    elif mi == 0:
        return np.eye(mat_a.shape[0])
    elif mi == 1:
        return mat_a
    elif mi == 3:
        mat_b = np.dot(temp,mat_a)
        return mat_b
    elif mi > 3:
        for i in range(mi-3):
            temp = np.dot(temp,mat_a)
        mat_b = np.dot(temp,mat_a)
        return mat_b

def GSHP(device,dict_load,period,day,G_ghe,season,dict_ini,num_horizon,max_radii,z_hp_c0,z_hp_h0):
    start_time = time.time()
    heating_load = dict_load['g_demand']
    cooling_load = dict_load['q_demand']
    r_solar = dict_load['r_solar']
    
    t_s_ini2 = dict_ini['t_s_ini2']
    t_s_ini3 = dict_ini['t_s_ini3']
    t_s_ini4 = dict_ini['t_s_ini4']
    
    c = 4.2e3 /3600  # J/(kg℃)
    m_ghe = 22.07736
    e1 = 24.696 
    
    kai = 2.07  # W/(m K)
    L = 192 # m
    rouc = 2.44e6 # soil volumetric heat capacity J/m3 K
    
    t_g=13.6
    
    # Other device parameters
    # Heat pump
    P_hp_h_upper = 20.56
    P_hp_c_upper = 18.8 
    yita_eb=0.95# electric boiler efficiency COP
    lambda_ele_in = [0.3256,0.3256,0.3256,0.3256,0.3256,0.3256,0.3256,0.6398,
                     0.9541,0.9541,0.9541,(0.9541+0.6398)/2,0.6398,0.6398,0.6398,0.6398,
                     0.6398,0.6398,(0.9541+0.6398)/2,0.9541,0.9541,0.9541,0.9541,0.3256]
    lambda_ele_out = device['out']
    p_transformer=200
    g_storage = 432
    q_storage = 432
    g_hwt0=[0,0,0,160]
    q_cwt0=[0,80,0,0]
    
    k_pv=0.21
    S_pv=device['pv']
    
    # Corrected parameters
    k1_2A=2
    k2_2A=4
    k3_2A=1.5
    k4_2A=2
    k1_3=2
    k2_3=6
    k3_3=1
    k4_3=2
    k1_4=2
    k2_4=8
    d=4.5
    
    # Generate radii for annular partitioning
    r_b = 0.0775 # borehole radius
    ratio = 1.3 # expansion factor
    radius = max_radii*(1-ratio)/(1-ratio**num_horizon) # initial annular thickness
    radii = np.zeros(num_horizon) # initialize annular radius vector
    rsum = r_b
    # Annular radius vector
    for i in range(num_horizon):
        rsum = rsum + radius * (ratio ** i)
        radii[i] = rsum
    radii_m = np.zeros(num_horizon) # initialize equivalent centroid positions of annuli
    # Equivalent centroid positions of annuli
    for i in range(num_horizon):
        if i == 0:
            radii_m[i] = math.sqrt((r_b**2 + radii[i] ** 2)/2)
        else:
            radii_m[i] = math.sqrt((radii[i-1] ** 2 + radii[i] ** 2)/2)
    print(radii)
            
    # Initialize thermal resistance
    resistance = np.zeros(num_horizon+1)
    # Thermal resistance, in K/W
    for i in range(num_horizon+1):
        if i == 0:
            # Thermal resistance between the first annulus and the borehole wall
            resistance[i] = 1/2/math.pi/L/kai*math.log(radii_m[i]/r_b)
        elif i == num_horizon:
            # Thermal resistance between the last annulus and undisturbed soil
            resistance[i] = 1/2/math.pi/L/kai*math.log(radii[i-1]/radii_m[i-1])
        else:
            # Thermal resistance between annuli
            resistance[i] = 1/2/math.pi/L/kai*math.log(radii_m[i]/radii_m[i-1])
    print(resistance)
    # resistance.pop(0)
        
    # Initialize heat capacity, in J/K
    capacity=np.zeros(num_horizon)
    for i in range(num_horizon):
        if i == 0:
            capacity[i] = rouc * math.pi * (radii[i] ** 2 - r_b ** 2) * L
        else:
            capacity[i] = rouc * math.pi * (radii[i] ** 2 - radii[i-1] ** 2) * L
    print(capacity)
    
    # Correct thermal resistance and heat capacity
    resistance_2A=[resistance[0]]
    resistance_3=[resistance[0]]
    resistance_4=[resistance[0]]
    capacity_2A=[]
    capacity_3=[]
    capacity_4=[]
    for i in range(num_horizon):
        if radii_m[i]<=d/2:
            resistance_2A.append(resistance[i+1])
            resistance_3.append(resistance[i+1])
            resistance_4.append(resistance[i+1])
            capacity_2A.append(capacity[i])
            capacity_3.append(capacity[i])
            capacity_4.append(capacity[i])
        elif radii_m[i]>d/2 and radii_m[i]<d/math.sqrt(2):
            b=math.acos(d/2/radii_m[i])
            a_2A=k1_2A*math.pi - k2_2A*b
            a_3=k1_3*math.pi - k2_3*b
            a_4=k1_4*math.pi - k2_4*b
            resistance_2A.append(resistance[i+1]*2*math.pi/a_2A)
            resistance_3.append(resistance[i+1]*2*math.pi/a_3)
            resistance_4.append(resistance[i+1]*2*math.pi/a_4)
            capacity_2A.append(capacity[i]/2/math.pi*a_2A)
            capacity_3.append(capacity[i]/2/math.pi*a_3)
            capacity_4.append(capacity[i]/2/math.pi*a_4)
            inter_resistance_scale = 90
            resistance_inter = 1/2/math.pi/L/kai*math.log(radii[i-1]/radii_m[i-1])
            resistance_inter_24 = (resistance_inter*2*math.pi/a_2A + resistance_inter*2*math.pi/a_4)*inter_resistance_scale
            resistance_inter_34 = (resistance_inter*2*math.pi/a_3 + resistance_inter*2*math.pi/a_4)*inter_resistance_scale
            
        else:
            b=math.acos(d/2/radii_m[i])
            a_2A=k3_2A*math.pi - k4_2A*b
            a_3=k3_3*math.pi - k4_3*b
            resistance_2A.append(resistance[i+1]*2*math.pi/a_2A)
            resistance_3.append(resistance[i+1]*2*math.pi/a_3)
            capacity_2A.append(capacity[i]/2/math.pi*a_2A)
            capacity_3.append(capacity[i]/2/math.pi*a_3)

    len_4 = len(capacity_4)
    a2_mat = np.zeros((num_horizon,num_horizon))
    a3_mat = np.zeros((num_horizon,num_horizon))
    a4_mat = np.zeros((len_4,len_4))
    b2_mat = np.zeros(num_horizon) # np.zeros((num_horizon,1)) # fast-timescale control coefficient
    b3_mat = np.zeros(num_horizon) # np.zeros((num_horizon,1)) # fast-timescale control coefficient
    b4_mat = np.zeros(len_4) # np.zeros((num_horizon,1)) # fast-timescale control coefficient
    c2_mat = np.zeros(num_horizon) # np.zeros((num_horizon,1)) # coefficient before the fast-timescale constant
    c3_mat = np.zeros(num_horizon) # np.zeros((num_horizon,1)) # coefficient before the fast-timescale constant
    d2_mat = np.zeros(num_horizon) # np.zeros((num_horizon,1)) # fast-timescale control coefficient
    d3_mat = np.zeros(num_horizon) # np.zeros((num_horizon,1)) # fast-timescale control coefficient
    d4_mat = np.zeros(len_4) # np.zeros((num_horizon,1)) # fast-timescale control coefficient
    e4_mat = np.zeros(len_4) # np.zeros((num_horizon,1)) # fast-timescale control coefficient
    for n in range(num_horizon):
        if n == 0:
            a2_mat[n,n] = 1 - 1/capacity_2A[n]/resistance_2A[n+1]*3600
            a2_mat[n,n+1] = 1/capacity_2A[n]/resistance_2A[n+1]*3600
            a3_mat[n,n] = 1 - 1/capacity_3[n]/resistance_3[n+1]*3600
            a3_mat[n,n+1] = 1/capacity_3[n]/resistance_3[n+1]*3600
            a4_mat[n,n] = 1 - 1/capacity_4[n]/resistance_4[n+1]*3600
            a4_mat[n,n+1] = 1/capacity_4[n]/resistance_4[n+1]*3600
            b2_mat[0] = 1/capacity_2A[0]*1000/16*3600
            b3_mat[0] = 1/capacity_3[0]*1000/16*3600
            b4_mat[0] = 1/capacity_4[0]*1000/16*3600
        elif n == num_horizon-1:
            a2_mat[n,n-1] = 1/capacity_2A[n]/resistance_2A[n]*3600
            a2_mat[n,n] = 1 - 1/capacity_2A[n]/resistance_2A[n]*3600 - 1/capacity_2A[n]/resistance_2A[n+1]*3600
            a3_mat[n,n-1] = 1/capacity_3[n]/resistance_3[n]*3600
            a3_mat[n,n] = 1 - 1/capacity_3[n]/resistance_3[n]*3600 - 1/capacity_3[n]/resistance_3[n+1]*3600
            c2_mat[n] = 1/capacity_2A[n]/resistance_2A[n+1]*3600
            c3_mat[n] = 1/capacity_3[n]/resistance_3[n+1]*3600
        elif n < len_4-1:
            a2_mat[n,n-1] = 1/capacity_2A[n]/resistance_2A[n]*3600
            a2_mat[n,n] = 1 - 1/capacity_2A[n]/resistance_2A[n]*3600 - 1/capacity_2A[n]/resistance_2A[n+1]*3600
            a2_mat[n,n+1] = 1/capacity_2A[n]/resistance_2A[n+1]*3600
            a3_mat[n,n-1] = 1/capacity_3[n]/resistance_3[n]*3600
            a3_mat[n,n] = 1 - 1/capacity_3[n]/resistance_3[n]*3600 - 1/capacity_3[n]/resistance_3[n+1]*3600
            a3_mat[n,n+1] = 1/capacity_3[n]/resistance_3[n+1]*3600
            a4_mat[n,n-1] = 1/capacity_4[n]/resistance_4[n]*3600
            a4_mat[n,n] = 1 - 1/capacity_4[n]/resistance_4[n]*3600 - 1/capacity_4[n]/resistance_4[n+1]*3600
            a4_mat[n,n+1] = 1/capacity_4[n]/resistance_4[n+1]*3600
        elif n == len_4-1:
            a2_mat[n,n-1] = 1/capacity_2A[n]/resistance_2A[n]*3600
            a2_mat[n,n] = 1 - 1/capacity_2A[n]/resistance_2A[n]*3600 - 1/capacity_2A[n]/resistance_2A[n+1]*3600 - 1/capacity_2A[n]/resistance_inter_24*3600
            a2_mat[n,n+1] = 1/capacity_2A[n]/resistance_2A[n+1]*3600
            a3_mat[n,n-1] = 1/capacity_3[n]/resistance_3[n]*3600
            a3_mat[n,n] = 1 - 1/capacity_3[n]/resistance_3[n]*3600 - 1/capacity_3[n]/resistance_3[n+1]*3600 - 1/capacity_3[n]/resistance_inter_34*3600
            a3_mat[n,n+1] = 1/capacity_3[n]/resistance_3[n+1]*3600
            a4_mat[n,n-1] = 1/capacity_4[n]/resistance_4[n]*3600
            a4_mat[n,n] = 1 - 1/capacity_4[n]/resistance_4[n]*3600 - 1/capacity_4[n]/resistance_inter_24*3600 -2/capacity_4[n]/resistance_inter_34*3600
            d2_mat[n] = 1/capacity_2A[n]/resistance_inter_24*3600
            d3_mat[n] = 1/capacity_3[n]/resistance_inter_34*3600
            d4_mat[n] = 1/capacity_4[n]/resistance_inter_24*3600
            e4_mat[n] = 2/capacity_4[n]/resistance_inter_34*3600
        else:
            a2_mat[n,n-1] = 1/capacity_2A[n]/resistance_2A[n]*3600
            a2_mat[n,n] = 1 - 1/capacity_2A[n]/resistance_2A[n]*3600 - 1/capacity_2A[n]/resistance_2A[n+1]*3600
            a2_mat[n,n+1] = 1/capacity_2A[n]/resistance_2A[n+1]*3600
            a3_mat[n,n-1] = 1/capacity_3[n]/resistance_3[n]*3600
            a3_mat[n,n] = 1 - 1/capacity_3[n]/resistance_3[n]*3600 - 1/capacity_3[n]/resistance_3[n+1]*3600
            a3_mat[n,n+1] = 1/capacity_3[n]/resistance_3[n+1]*3600
                   

    
    prob = gp.Model("gshp")
    prob.setParam('OutputFlag', 1)
    v_st = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"v_st{i}") for i in range(period)]  # kW
    
    p_g = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"p_g{i}") for i in range(period)]  # kW
    p_u = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"p_u{i}") for i in range(period)]  # kW
    p_eb = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"p_eb{i}") for i in range(period)]  # kW
    p_hp = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"p_hp{i}") for i in range(period)]  # kW
    p_pump = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"p_pump{i}") for i in range(period)]  # kW
    p_hp_c = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"p_hp_c{i}") for i in range(period)]  # kW
    p_hp_h = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"p_hp_h{i}") for i in range(period)]  # kW
    g_hp = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"g_hp{i}") for i in range(period)]  # kW
    q_hp = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"q_hp{i}") for i in range(period)]  # kW
    g_hp_ghe = [prob.addVar(lb=0, ub=144, vtype=GRB.CONTINUOUS, name=f"g_hp_ghe{i}") for i in range(period)]  # kW
    g_eb_ghe = [prob.addVar(lb=0, ub=144, vtype=GRB.CONTINUOUS, name=f"g_eb_ghe{i}") for i in range(period)]  # kW
    g_ghe_hp = [prob.addVar(lb=0, ub=144, vtype=GRB.CONTINUOUS, name=f"g_ghe_hp{i}") for i in range(period)]  # kW
    
    g_ghe = prob.addMVar((period), lb=-144, ub=144, vtype=GRB.CONTINUOUS, name="g_ghe")
    
    g_eb = [prob.addVar(lb=0, ub=134.4, vtype=GRB.CONTINUOUS, name=f"g_eb{i}") for i in range(period)]  # kW
    g_hwt = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"g_hwt{i}") for i in range(period+1)]  # kW
    q_cwt = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"q_cwt{i}") for i in range(period+1)]  # kW
    g_in = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"g_in{i}") for i in range(period)]  # kW
    g_out = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"g_out{i}") for i in range(period)]  # kW
    q_in = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"q_in{i}") for i in range(period)]  # kW
    q_out = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"q_out{i}") for i in range(period)]  # kW
    
    t_gheout = [prob.addVar(lb=3.5, ub=33, vtype=GRB.CONTINUOUS, name=f"t_gheout{i}") for i in range(period)]
    t_gheout_2 = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"t_gheout_2{i}") for i in range(period)]
    t_gheout_3 = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"t_gheout_3{i}") for i in range(period)]
    t_gheout_4 = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"t_gheout_4{i}") for i in range(period)]
    t_ghein = [prob.addVar(lb=3.5, ub=38, vtype=GRB.CONTINUOUS, name=f"t_ghein{i}") for i in range(period)]
    t_ghein_2 = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"t_ghein_2{i}") for i in range(period)]
    t_ghein_3 = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"t_ghein_3{i}") for i in range(period)]
    t_ghein_4 = [prob.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"t_ghein_4{i}") for i in range(period)]
    
    t_s_2 = prob.addMVar((num_horizon,period+1), lb=-50, ub=50, vtype=GRB.CONTINUOUS, name="t_s_2")
    t_s_3 = prob.addMVar((num_horizon,period+1), lb=-50, ub=50, vtype=GRB.CONTINUOUS, name="t_s_3")
    t_s_4 = prob.addMVar((len_4,period+1), lb=-50, ub=50, vtype=GRB.CONTINUOUS, name="t_s_4")
    
    z_hp_c = [prob.addVar(lb=0, ub=1, vtype=GRB.BINARY, name=f"z_hp_c{i}") for i in range(period)]
    z_hp_h = [prob.addVar(lb=0, ub=1, vtype=GRB.BINARY, name=f"z_hp_h{i}") for i in range(period)]
    z_g = [prob.addVar(lb=0, ub=1, vtype=GRB.BINARY, name=f"z_g{i}") for i in range(period)]
    z_u = [prob.addVar(lb=0, ub=1, vtype=GRB.BINARY, name=f"z_u{i}") for i in range(period)]
    z_ghe = [prob.addVar(lb=0, ub=1, vtype=GRB.BINARY, name=f"z_ghe{i}") for i in range(period)]
    y_st = [prob.addVar(lb=0, ub=1, vtype=GRB.BINARY, name=f"z_u{i}") for i in range(period)]
    y_sh = [prob.addVar(lb=0, ub=1, vtype=GRB.BINARY, name=f"z_u{i}") for i in range(period)]
    
    cop_hp = [prob.addVar(lb=0, ub=20, vtype=GRB.CONTINUOUS, name=f"cop_hp{i}") for i in range(period)]  # kg/s
    eer_hp = [prob.addVar(lb=0, ub=15, vtype=GRB.CONTINUOUS, name=f"eer_hp{i}") for i in range(period)]  # kg/s
    
    prob.setObjective(gp.quicksum([lambda_ele_in[i]*p_g[i] for i in range(period)]) -
                      lambda_ele_out*gp.quicksum(p_u)+gp.quicksum(v_st), GRB.MINIMIZE)
    eps = abs(G_ghe) * 0.01  # Define the epsilon value for solver gap loss
    prob.addConstr(gp.quicksum(g_ghe)<=G_ghe+eps)
    prob.addConstr(gp.quicksum(g_ghe)>=G_ghe)
    
    for n in range(num_horizon):
        prob.addConstr(t_s_2[n,0] == t_s_ini2[n])
        prob.addConstr(t_s_3[n,0] == t_s_ini3[n])
    for n in range(len_4):
        prob.addConstr(t_s_4[n,0] == t_s_ini4[n])
    
    prob.addConstr(g_hwt[0]==g_hwt0[season])
    prob.addConstr(g_hwt[0]==g_hwt[-1])
    prob.addConstr(q_cwt[0]==q_cwt0[season])
    prob.addConstr(q_cwt[0]==q_cwt[-1])
    for i in range(period):
        # System energy balance
        prob.addConstr(p_g[i] + k_pv*S_pv*r_solar[i] == p_hp[i] + p_eb[i] + p_u[i] + p_pump[i])# 
        prob.addConstr(g_eb[i] + g_hp[i] + g_out[i] == heating_load[i] + g_in[i])
        prob.addConstr(q_hp[i] + q_out[i] == cooling_load[i] + q_in[i])
        #electrical boiler
        prob.addConstr(g_eb[i] + g_eb_ghe[i] == yita_eb*p_eb[i])
        # Water storage device
        if season == 0 or season == 2:
            prob.addConstr(g_in[i] == 0)
            prob.addConstr(g_out[i] == 0)
            prob.addConstr(q_in[i] == 0)
            prob.addConstr(q_out[i] == 0)
        elif season == 1:
            prob.addConstr(q_cwt[i+1] - q_cwt[i] == q_in[i] - q_out[i]-0.01*q_storage)
            prob.addConstr(q_cwt[i] + q_in[i] <= q_storage)
        else:
            prob.addConstr(g_hwt[i+1] - g_hwt[i] == g_in[i] - g_out[i]-0.01*g_storage)
            prob.addConstr(g_hwt[i] + g_in[i] <= g_storage)
        #power grid
        prob.addConstr(z_g[i] + z_u[i] <= 1)
        prob.addConstr(p_g[i] <= z_g[i] * p_transformer)
        prob.addConstr(p_u[i] <= z_u[i] * p_transformer)
        # Heat pump section
        prob.addConstr(p_hp[i] == p_hp_h[i] + p_hp_c[i])
        prob.addConstr(p_hp_h[i] <= z_hp_h[i] * P_hp_h_upper)
        prob.addConstr(p_hp_c[i] <= z_hp_c[i] * P_hp_c_upper)
        prob.addConstr(p_hp_c[i] >= z_hp_c[i] * 4)
        prob.addConstr(p_hp_h[i] >= z_hp_h[i] * 4)
        prob.addConstr(g_hp[i] <= z_hp_h[i] * 144)
        prob.addConstr(q_hp[i] <= z_hp_c[i] * 144)
        prob.addConstr(z_hp_c[i] + z_hp_h[i] <= 1)
        prob.addConstr(eer_hp[i] == -0.1601 * t_ghein[i] + 0.1724 * 10 + 9.303)
        prob.addConstr((z_hp_c[i] == 1) >> (q_hp[i]*12.5==106.5*eer_hp[i]+7*p_hp_c[i]*12.5-745.5))
        prob.addConstr((z_hp_c[i] == 0) >> (q_hp[i]==0))
        prob.addConstr(cop_hp[i] == 0.1115 * t_ghein[i] - 0.1143 * 50 + 9.23)
        prob.addConstr((z_hp_h[i] == 1) >> (g_hp[i]*12.5==139.5*cop_hp[i]+5*p_hp_h[i]*12.5-697.5))
        prob.addConstr((z_hp_h[i] == 0) >> (g_hp[i]==0))
        if i==0:
            prob.addConstr(z_hp_c[i] + z_hp_h[i] == z_hp_c0 + z_hp_h0 + y_st[i] - y_sh[i])
        else:
            prob.addConstr(z_hp_c[i] + z_hp_h[i] == z_hp_c[i-1] + z_hp_h[i-1] + y_st[i] - y_sh[i])
        prob.addConstr(y_st[i] + y_sh[i] <= 1)
        prob.addConstr(y_st[i] * 0.5 == v_st[i])

        prob.addConstr(g_hp[i] == p_hp_h[i] + g_ghe_hp[i])
        prob.addConstr(q_hp[i] + p_hp_c[i] == g_hp_ghe[i])
        prob.addConstr(g_ghe[i] == g_hp_ghe[i] - g_ghe_hp[i] + g_eb_ghe[i])
        prob.addConstr(g_hp_ghe[i] <= z_hp_c[i] * 160)
        prob.addConstr(g_ghe_hp[i] <= z_hp_h[i] * 160)
        prob.addConstr(g_eb_ghe[i] <= (1-z_hp_h[i]) * 144)
        
        M_ghe = 144

        prob.addConstr(g_ghe[i] <= M_ghe * z_ghe[i])
        prob.addConstr(g_ghe[i] >= -M_ghe * z_ghe[i])
        prob.addConstr(p_pump[i] == 2.4 * z_ghe[i])

        # Ground heat exchanger section
        # Temperature aggregation
        prob.addConstr(t_ghein[i] == (4 * t_ghein_2[i] + 8 * t_ghein_3[i] + 4 * t_ghein_4[i])/16)
        prob.addConstr(t_gheout[i] == (4 * t_gheout_2[i] + 8 * t_gheout_3[i] + 4 * t_gheout_4[i])/16)
        # Ground heat exchanger model
        prob.addConstr(g_ghe[i] == e1 * (t_ghein_2[i] - t_s_2[0,i]))
        prob.addConstr(g_ghe[i] == c * m_ghe * (t_ghein_2[i] - t_gheout_2[i]))
        prob.addConstr(g_ghe[i] == e1 * (t_ghein_3[i] - t_s_3[0,i]))
        prob.addConstr(g_ghe[i] == c * m_ghe * (t_ghein_3[i] - t_gheout_3[i]))
        prob.addConstr(g_ghe[i] == e1 * (t_ghein_4[i] - t_s_4[0,i]))
        prob.addConstr(g_ghe[i] == c * m_ghe * (t_ghein_4[i] - t_gheout_4[i]))
                
        # Soil model
        prob.addConstr(t_s_2[:,i+1] == a2_mat @ t_s_2[:,i] + b2_mat*g_ghe[i] + c2_mat*t_g + d2_mat*t_s_4[len_4-1,i])
        prob.addConstr(t_s_3[:,i+1] == a3_mat @ t_s_3[:,i] + b3_mat*g_ghe[i] + c3_mat*t_g + d3_mat*t_s_4[len_4-1,i])
        prob.addConstr(t_s_4[:,i+1] == a4_mat @ t_s_4[:,i] + b4_mat*g_ghe[i] + d4_mat*t_s_2[len_4-1,i] + e4_mat*t_s_3[len_4-1,i])
        
          
        
    prob.params.MIPGap = 0.01
    prob.params.Method=1
    prob.params.NumericFocus=2
    prob.params.Presolve=0
    try:
        prob.optimize()
        elapsed_time = time.time() - start_time
    except gp.GurobiError:
        print("firstday Optimize failed due to non-convexity")
    if prob.status == GRB.INFEASIBLE or prob.status == 4:
        print('Model is infeasible111')
        prob.computeIIS()
        prob.write('opmodel.ilp')
        return 1
        print("Irreducible inconsistent subsystem is written to file 'model.ilp'")
    return{'objective': prob.objVal,
           'elapsed_time': elapsed_time,
           'lambda_ele_in':lambda_ele_in,
           'g_demand':heating_load,
           'q_demand': cooling_load,
           'gap':prob.getAttr("MIPGap"),
           'p_pv':list(k_pv*S_pv*np.array(r_solar)),
           'z_hp_c':[z_hp_c[i].X for i in range(period)],
           'z_hp_h':[z_hp_h[i].X for i in range(period)],
           'y_st':[y_st[i].X for i in range(period)],
           'y_sh':[y_sh[i].X for i in range(period)],
           'v_st':[v_st[i].X for i in range(period)],
           'p_g':[p_g[i].X for i in range(period)],
           'p_u':[-p_u[i].X for i in range(period)],
           'p_eb':[-p_eb[i].X for i in range(period)],
           'p_hp':[-p_hp[i].X for i in range(period)],
           'p_hp_c':[p_hp_c[i].X for i in range(period)],
           'p_hp_h':[p_hp_h[i].X for i in range(period)],
           'p_pump':[p_pump[i].X for i in range(period)],
                
           'g_oi':[g_out[i].X-g_in[i].X for i in range(period)],
           'g_hwt':[g_hwt[i].X for i in range(period)],
           'g_eb':[g_eb[i].X for i in range(period)],
           'g_hp':[g_hp[i].X for i in range(period)],
           'g_hp_ghe':[g_hp_ghe[i].X for i in range(period)],
           'g_eb_ghe':[g_eb_ghe[i].X for i in range(period)],
           'g_ghe_hp':[g_ghe_hp[i].X for i in range(period)],
           'g_ghe':(g_ghe.X).tolist(),
           'q_hp':[q_hp[i].X for i in range(period)],
           'q_oi':[q_out[i].X-q_in[i].X for i in range(period)],
           'q_cwt':[q_cwt[i].X for i in range(period)],
           'cop_hp':[cop_hp[i].X for i in range(period)],
           'eer_hp':[eer_hp[i].X for i in range(period)],
           
           't_gheout':[t_gheout[i].X for i in range(period)],
           't_ghein':[t_ghein[i].X for i in range(period)],
           't_s_2':(t_s_2.X).tolist(),
           't_s_3':(t_s_3.X).tolist(),
           't_s_4':(t_s_4.X).tolist(),
           }