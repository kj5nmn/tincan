"""
tc_built_html_table.py:
	This script is part of Tin~Can Simple Tone Modulation (TC\~STM) project. Tin~Can is a digital communications solution
	designed for extreme weak signal (<= -20 dB SNR) amateur radio HF SSB data communications.

Project repository: https://git.new/tincan

Public Domain Dedication
	This script is dedicated to the public domain under the Creative Commons CC0 1.0 Universal (CC0 1.0) Public Domain
	Dedication. To the extent possible under law, the author(s) have waived all copyright and related or neighboring
	rights to this work. You may copy, modify, distribute, and perform the work, even for commercial purposes, all
	without asking permission. Full legal text: https://creativecommons.org/publicdomain/zero/1.0/

Author: Richard Buckmaster - KJ5NMN
Initial Publication Date: 8-June-2026
Version: 1.0
Status: Released

Description:
	Generates an HTML table from the accumulated test results.

"""
import glob

from natsort import os_sorted

def build_html_table():

	# Count the number of test run results files
	# Accumulate demod test results in a dict
	htrf_pat = f'./test_data/@demod_test_*_res.txt'
	rflist = os_sorted(glob.glob(htrf_pat))
	if len(rflist) == 0:
		print(f'No test results files found.')
		return

	total_passes = len(rflist) * 10

	tc_stm_results: dict = {}

	rflist = ['./test_data/@@accumulated_res.md']
	for rfile in rflist:
		rlines = open(rfile, 'r').readlines()
		line = 0
		for rline in rlines:
			# Each line records the results of a single test pass.
			# The format: <tps>:<duration>:<noise>:<success-cnt>:<ecc-correction-pct>
			# Skip 2 header lines
			if line < 2:
				line += 1
				continue

			# |SNR dB|Dur|TPS-1 %|TPS-2 %|
			# |---|---|---|---|
			# |-10|50|59|58|
			vals = rline.replace('\n','').split('|')
			duration = int(vals[1])
			snr_db = int(vals[2])
			tps_1_cnt = int(vals[3])
			tps_2_cnt = int(vals[4])

			# expand structure as needed
			if duration not in tc_stm_results:
				tc_stm_results[duration] = {}
				tc_stm_results[duration][1] = {}
				tc_stm_results[duration][1]["pct-100"] = 0
				tc_stm_results[duration][1]["best"] = 0
				tc_stm_results[duration][1]["best-single"] = 0
				tc_stm_results[duration][1]["best-single-cnt"] = 0

				tc_stm_results[duration][2] = {}
				tc_stm_results[duration][2]["pct-100"] = 0
				tc_stm_results[duration][2]["best"] = 0
				tc_stm_results[duration][2]["best-single"] = 0
				tc_stm_results[duration][2]["best-single-cnt"] = 0

			dur_res = tc_stm_results[duration]
			if tps_1_cnt >= (total_passes * 0.90) and dur_res[1]["pct-100"] > snr_db:
				dur_res[1]["pct-100"] = snr_db
				dur_res[1]["best"] = tps_1_cnt

			if tps_1_cnt > 0 and dur_res[1]["best-single"] > snr_db:
				dur_res[1]["best-single"] = snr_db
				dur_res[1]["best-single-cnt"] = tps_1_cnt

			if tps_2_cnt >= (total_passes * 0.90) and dur_res[2]["pct-100"] > snr_db:
				dur_res[2]["pct-100"] = snr_db
				dur_res[2]["best"] = tps_2_cnt

			if tps_2_cnt > 0 and dur_res[2]["best-single"] > snr_db:
				dur_res[2]["best-single"] = snr_db
				dur_res[2]["best-single-cnt"] = tps_2_cnt

			continue

		# End line loop
	# End file loop

	tbl_file_name = f'./test_data/@@html_table.html'
	tbl_file = open(tbl_file_name, 'w')

	# Table headers
	# <table>
	tbl_file.write('<table>\n')
	# 	<tr>
	tbl_file.write('\t<tr>\n')
	# 		<th rowspan="2">Duration</th>
	tbl_file.write('\t\t<th rowspan="2" style="text-align: center; vertical-align: bottom">Duration</th>\n')
	# 		<th colspan="2" style="text-align: center">TPS-2</th>
	tbl_file.write('\t\t<th colspan="3" style="text-align: center">TPS-2</th>\n')
	# 		<th colspan="2" style="text-align: center">TPS-1</th>
	tbl_file.write('\t\t<th colspan="3" style="text-align: center">TPS-1</th>\n')
	# 	</tr>
	tbl_file.write('\t</tr>\n')
	# 	<tr>
	tbl_file.write('\t<tr>\n')
	#		<th style="text-align: center">bps</th>
	tbl_file.write(f'\t\t<th style="text-align: center; vertical-align: bottom">bps</th>\n')
	# 		<th style="text-align: center">>= 90%</th>
	tbl_file.write(f'\t\t<th style="text-align: center">>= 90%<br>(Success Pct)</th>\n')
	# 		<th style="text-align: center">Best Single</th>
	tbl_file.write(f'\t\t<th style="text-align: center">Best Single<br>(Success Pct)</th>\n')
	#		<th style="text-align: center">bps</th>
	tbl_file.write(f'\t\t<th style="text-align: center; vertical-align: bottom">bps</th>\n')
	# 		<th style="text-align: center">>= 90%</th>
	tbl_file.write(f'\t\t<th style="text-align: center">>= 90%<br>(Success Pct)</th>\n')
	# 		<th style="text-align: center">Best Single</th>
	tbl_file.write(f'\t\t<th style="text-align: center">Best Single<br>(Success Pct)</th>\n')
	tbl_file.flush()

	for duration in list(tc_stm_results.keys()):
		# 	<tr>
		tbl_file.write(f'\t<tr>\n') # Duration row
		# 		<td style="text-align: center">50 ms</td>
		tbl_file.write(f'\t\t<td style="text-align: center">{duration} ms</td>\n')
		tps_1_res = tc_stm_results[duration][1]
		tps_1_bcnt = tc_stm_results[duration][1]["best-single"]
		tps_1_bpct = tc_stm_results[duration][1]["best-single-cnt"]

		tps_2_res = tc_stm_results[duration][2]
		tps_2_bcnt = tc_stm_results[duration][2]["best-single"]
		tps_2_bpct = tc_stm_results[duration][2]["best-single-cnt"]


		# 		<td style="text-align: center">160</td>
		tbl_file.write(f'\t\t<td style="text-align: center">{(1000.0 / duration) * 8}</td>\n')
		# 		<td style="text-align: center">>= -27</td>
		tbl_file.write(f'\t\t<td style="text-align: center">>= {tps_2_res["pct-100"]} dB ({tps_2_res["best"]}%)</td>\n')
		# 		<td style="text-align: center">-30</td>
		tbl_file.write(f'\t\t<td style="text-align: center">{tps_2_res["best-single"]} dB ({tps_2_bpct}%)</td>\n')
		# 		<td style="text-align: center">160</td>
		tbl_file.write(f'\t\t<td style="text-align: center">{(1000.0 / duration) * 4}</td>\n')
		# 		<td style="text-align: center">>= -29</td>
		tbl_file.write(f'\t\t<td style="text-align: center">>= {tps_1_res["pct-100"]} dB ({tps_1_res["best"]}%)</td>\n')
		# 		<td style="text-align: center">-34</td>
		tbl_file.write(f'\t\t<td style="text-align: center">{tps_1_res["best-single"]} dB ({tps_1_bpct}%)</td>\n')

		tbl_file.flush()
		# 	</tr>
		tbl_file.write('\t</tr>\n')
	# End duration loop

	# </table>
	tbl_file.write(f'</table>\n')
	tbl_file.flush()
	tbl_file.close()


if __name__ == "__main__":
	build_html_table()
