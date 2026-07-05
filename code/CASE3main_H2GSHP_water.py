# Adapted from Multi-timescale_main_temperatureV2_day_linearized_plus_new.py.
# This is the first case, comparing long-term operation costs of integrated energy systems
# with and without hydrogen, including ground source heat pumps.
# Putting the last day in winter is not ideal; try the first two days of spring instead.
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
import CASE3daygheAllyear_water
import CASE1_gheshort_water
import CASE1_H2GSHP_maxGHEV1_water
import CASE1_H2GSHP_minGHEV1_water

if __name__ == '__main__':
    wb = xlwt.Workbook()
    book2 = xlrd.open_workbook('ThermalLoad.xlsx')
    book3 = xlrd.open_workbook('PVgeneration.xls')
    f=book2.sheet_by_index(0)
    f_pv=book3.sheet_by_index(0)
    yeartime=10# number of simulated years
    # period = 8760  # heating period: 11.15-3.15
    q_demand1 = []
    g_demand1 = []
    r_solar1 = []
    
    for l in range(1,8761):
        q_demand1.append(float(f.cell(l,16).value))
        g_demand1.append(float(f.cell(l,17).value))
        r_solar1.append(float(f_pv.cell(l,3).value))
    q_demand = [[]]
    g_demand = [[]]
    r_solar = [[]]
    inputi=0
    dayi=0
    for i in range(8760):# full year
        inputi+=1
        if inputi==25:
            inputi=1
            dayi+=1
            q_demand.append([q_demand1[i]])
            g_demand.append([g_demand1[i]])
            r_solar.append([r_solar1[i]])
        else:
            q_demand[dayi].append(q_demand1[i])
            g_demand[dayi].append(g_demand1[i])
            r_solar[dayi].append(r_solar1[i])
    period=24
    ele_load_day=[]
    q_demand_day = []
    g_demand_day = []
    r_solar_day = []
    for l in range(365):# full year
        q_demand_day.append(sum([float(f.cell(l*24+hour+1,16).value) for hour in range(24)]))
        g_demand_day.append(sum([float(f.cell(l*24+hour+1,17).value) for hour in range(24)]))
        r_solar_day.append(sum([float(f_pv.cell(l*24+hour+1,3).value) for hour in range(24)]))
    dict_long_load = {'g_demand': g_demand_day, 'q_demand': q_demand_day, 'r_solar': r_solar_day}
        
    max_g = wb.add_sheet('max')
    min_g = wb.add_sheet('min')
    result = wb.add_sheet('result')
    max_g10 = wb.add_sheet('max_g10')
    min_g10 = wb.add_sheet('min_g10')
    result10 = wb.add_sheet('result10')
    sheet4 = wb.add_sheet('sheet4')
    styleBlueBkg = xlwt.easyxf('pattern: pattern solid, fore_colour yellow;')  # yellow
    styleBlueBkg_red = xlwt.easyxf('pattern: pattern solid, fore_colour red;')  # red
    styleBlueBkg_blue = xlwt.easyxf('pattern: pattern solid, fore_colour blue;')  # blue
    rundir = "result/"
    S_pv=560
    device={'pv':S_pv,'out':0}
    
    num_horizon = 14
    max_radii = 10
    len_4 = 10
    t_g = 13.6
    t_s_ini2 = [13.6 for i in range(num_horizon)]
    t_s_ini3 = [13.6 for i in range(num_horizon)]
    t_s_ini4 = [13.6 for i in range(len_4)]
    dict_ts = {'t_s_ini2': t_s_ini2, 't_s_ini3': t_s_ini3, 't_s_ini4': t_s_ini4,
                }
    yes_ghe = [0 for i in range(24)]
    yes_t_s_2 = [13.6 for i in range(24)]
    yes_t_s_3 = [13.6 for i in range(24)]
    yes_t_s_4 = [13.6 for i in range(24)]
    yes_dict = {'yes_ghe': yes_ghe,  'yes_t_s_2': yes_t_s_2, 'yes_t_s_3': yes_t_s_3,'yes_t_s_4': yes_t_s_4}
    
    sum_opex=[]
    sum_time=[]
    opex=0
    solve_time = 0
    for year in range(yeartime):
        if year < 5:
            max_sheet = max_g
            min_sheet = min_g
            result_sheet = result
            year_offset = year * 8760
        else:
            max_sheet = max_g10
            min_sheet = min_g10
            result_sheet = result10
            year_offset = (year - 5) * 8760
        opex=0
        solve_time = 0
        G_ghe_all_bu=0
        G_ghe_all_qu=0
        for day in range(365):
            year_day=year*365+day#how much days have passed since the first day of the first year
            if year_day == 0:
                z_hp_c0 = 0
                z_hp_h0 = 0
            if day<90:
                season =3
            elif day <90+61:
                season=0
            elif day < 90+61+122:
                season=1
            elif day < 90+61+122+31:
                season=2
            else:
                season=3
            dict_short_load = {'g_demand': g_demand[day], 'q_demand': q_demand[day], 'r_solar': r_solar[day]}
            max_ghe=CASE1_H2GSHP_maxGHEV1_water.GSHP(device,dict_short_load,period,year_day,season,dict_ts,num_horizon,max_radii,z_hp_c0,z_hp_h0)
            min_ghe=CASE1_H2GSHP_minGHEV1_water.GSHP(device,dict_short_load,period,year_day,season,dict_ts,num_horizon,max_radii,z_hp_c0,z_hp_h0)
            print(max_ghe['objective'])
            print(min_ghe['objective'])
            solve_time+=max_ghe['elapsed_time']
            solve_time+=min_ghe['elapsed_time']
            items = list(max_ghe.keys())
            if day == 0 and (year == 0 or year == 5):
                for i in range(len(items)):
                    max_sheet.write(0, i, items[i])
            num_2=0
            for i in range(len(items)):
                if type(max_ghe[items[i]]) == list:
                    if np.array(max_ghe[items[i]]).ndim == 2:
                        for n in range(len(max_ghe[items[i]])):
                            for j in range(period):
                                if j == 0:
                                    if day == 0:
                                        max_sheet.write(day*period+j+1+year_offset, i+n+num_2, (max_ghe[items[i]])[n][j],styleBlueBkg_red)
                                    else:
                                        max_sheet.write(day*period+j+1+year_offset, i+n+num_2, (max_ghe[items[i]])[n][j],styleBlueBkg)
                                else:
                                    max_sheet.write(day*period+j+1+year_offset, i+n+num_2, (max_ghe[items[i]])[n][j])
                        num_2 = len(max_ghe[items[i]]) + num_2
                    else:
                        for j in range(period):
                            if j==0:
                                if day == 0:
                                    max_sheet.write(day*period+j+1+year_offset, i, (max_ghe[items[i]])[j],styleBlueBkg_red)
                                else:
                                    max_sheet.write(day*period+j+1+year_offset, i, (max_ghe[items[i]])[j],styleBlueBkg)
                            else:
                                max_sheet.write(day*period+j+1+year_offset, i, (max_ghe[items[i]])[j])
                else:
                    if day ==0:
                        max_sheet.write(day*period+1+year_offset, i, max_ghe[items[i]],styleBlueBkg_red)
                    else:
                        max_sheet.write(day*period+1+year_offset, i, max_ghe[items[i]],styleBlueBkg)

            items = list(min_ghe.keys())
            if day == 0 and (year == 0 or year == 5):
                for i in range(len(items)):
                    min_sheet.write(0, i, items[i])
            num_2=0
            for i in range(len(items)):
                if type(min_ghe[items[i]]) == list:
                    if np.array(min_ghe[items[i]]).ndim == 2:
                        for n in range(len(min_ghe[items[i]])):
                            for j in range(period):
                                if j == 0:
                                    if day == 0:
                                        min_sheet.write(day*period+j+1+year_offset, i+n+num_2, (min_ghe[items[i]])[n][j],styleBlueBkg_red)
                                    else:
                                        min_sheet.write(day*period+j+1+year_offset, i+n+num_2, (min_ghe[items[i]])[n][j],styleBlueBkg)
                                else:
                                    min_sheet.write(day*period+j+1+year_offset, i+n+num_2, (min_ghe[items[i]])[n][j])
                        num_2 = len(min_ghe[items[i]]) + num_2
                    else:
                        for j in range(period):
                            if j==0:
                                if day == 0:
                                    min_sheet.write(day*period+j+1+year_offset, i, (min_ghe[items[i]])[j],styleBlueBkg_red)
                                else:
                                    min_sheet.write(day*period+j+1+year_offset, i, (min_ghe[items[i]])[j],styleBlueBkg)
                            else:
                                min_sheet.write(day*period+j+1+year_offset, i, (min_ghe[items[i]])[j])
                else:
                    if day ==0:
                        min_sheet.write(day*period+1+year_offset, i, min_ghe[items[i]],styleBlueBkg_red)
                    else:
                        min_sheet.write(day*period+1+year_offset, i, min_ghe[items[i]],styleBlueBkg)
                       
            G_ghe,res_long=CASE3daygheAllyear_water.GSHP(device,dict_long_load,day,year,dict_ts,max_ghe['objective'],min_ghe['objective'],num_horizon,max_radii,G_ghe_all_bu,G_ghe_all_qu,yes_dict)
            solve_time+=res_long['elapsed_time']
            print(year,day)
            if G_ghe<1e-3 and G_ghe>-1e-3:#prevent numerical error
                G_ghe=0
            
            res=CASE1_gheshort_water.GSHP(device,dict_short_load,period,year_day,G_ghe,season,dict_ts,num_horizon,max_radii,z_hp_c0,z_hp_h0)
            
            z_hp_c0 = res['z_hp_c'][-1]
            z_hp_h0 = res['z_hp_h'][-1]
            G_ghe_all_bu = G_ghe_all_bu + sum(res['g_eb_ghe']) + sum(res['g_hp_ghe'])
            G_ghe_all_qu = G_ghe_all_qu + sum(res['g_ghe_hp'])
            for n in range(num_horizon):
                t_s_ini2[n] = res['t_s_2'][n][-1]
                t_s_ini3[n] = res['t_s_3'][n][-1]
            for n in range(len_4):
                t_s_ini4[n] = res['t_s_4'][n][-1]
            dict_ts = {'t_s_ini2': t_s_ini2, 't_s_ini3': t_s_ini3, 't_s_ini4': t_s_ini4,
                        }
            yes_ghe = res['g_ghe']
            for i in range(period):
                yes_t_s_2[i] = res['t_s_2'][len_4-1][i]
                yes_t_s_3[i] = res['t_s_3'][len_4-1][i]
                yes_t_s_4[i] = res['t_s_4'][len_4-1][i]
            yes_dict = {'yes_ghe': yes_ghe,  'yes_t_s_2': yes_t_s_2, 'yes_t_s_3': yes_t_s_3,'yes_t_s_4': yes_t_s_4}
            opex+=res['objective']
            solve_time+=res['elapsed_time']


            items = list(res.keys())
            if day == 0 and (year == 0 or year == 5):
                for i in range(len(items)):
                    result_sheet.write(0, i, items[i])
            num_2=0
            for i in range(len(items)):
                if type(res[items[i]]) == list:
                    if np.array(res[items[i]]).ndim == 2:
                        for n in range(len(res[items[i]])):
                            for j in range(period):
                                if j == 0:
                                    if day == 0:
                                        result_sheet.write(day*period+j+1+year_offset, i+n+num_2, (res[items[i]])[n][j],styleBlueBkg_red)
                                    else:
                                        result_sheet.write(day*period+j+1+year_offset, i+n+num_2, (res[items[i]])[n][j],styleBlueBkg)
                                else:
                                    result_sheet.write(day*period+j+1+year_offset, i+n+num_2, (res[items[i]])[n][j])
                        num_2 = len(res[items[i]]) + num_2
                    else:
                        for j in range(period):
                            if j==0:
                                if res_long==1:
                                    result_sheet.write(day*period+j+1+year_offset, i, (res[items[i]])[j],styleBlueBkg_blue)
                                else:
                                    if day == 0:
                                        result_sheet.write(day*period+j+1+year_offset, i, (res[items[i]])[j],styleBlueBkg_red)
                                    else:
                                        result_sheet.write(day*period+j+1+year_offset, i, (res[items[i]])[j],styleBlueBkg)
                            else:
                                result_sheet.write(day*period+j+1+year_offset, i, (res[items[i]])[j])
                else:
                    if day ==0:
                        result_sheet.write(day*period+1+year_offset, i, res[items[i]],styleBlueBkg_red)
                    else:
                        result_sheet.write(day*period+1+year_offset, i, res[items[i]],styleBlueBkg)
            
        sum_opex.append(opex)
        sum_time.append(solve_time)
    sheet4.write(0, 0, 'OPEX')
    sheet4.write(1, 0, 'TIME')
    for i in range(yeartime):
        sheet4.write(0, i + 1, sum_opex[i])
        sheet4.write(1, i + 1, sum_time[i])
    print(sum_opex,sum_time)
    filename = rundir + 'result_10years.xls'
    wb.save(filename)
