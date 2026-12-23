# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Adventurous Systems

"""Number the [@key] citations of the paper source in order of first appearance and write the reference list.

Usage, from the repository root:
  .venv/bin/python paper/build_refs.py paper/spacetope_aei.src.md paper/spacetope_aei.md
"""
import re
import sys

D = "https://doi.org/"
U = " [REF: not yet checked against the source]"
REFS = {
 "eastman1973": "C.M. Eastman, Automated space planning, Artificial Intelligence 4 (1) (1973) 41–64. " + D + "10.1016/0004-3702(73)90008-8",
 "liggett2000": "R.S. Liggett, Automated facilities layout: past, present and future, Automation in Construction 9 (2) (2000) 197–215. " + D + "10.1016/S0926-5805(99)00005-9",
 "weber2022": "R.E. Weber, C. Mueller, C. Reinhart, Automated floorplan generation in architectural design: a review of methods and applications, Automation in Construction 140 (2022) 104385. " + D + "10.1016/j.autcon.2022.104385",
 "jabi2016": "W. Jabi, Linking design and simulation using non-manifold topology, Architectural Science Review 59 (4) (2016) 323–334. " + D + "10.1080/00038628.2015.1117959",
 "jabichatz2021": "W. Jabi, A. Chatzivasileiadi, Topologic: exploring spatial reasoning through geometry, topology, and semantics, in: Formal Methods in Architecture, Springer, 2021, pp. 277–285. " + D + "10.1007/978-3-030-57509-0_25",
 "wu2019": "W. Wu, X.-M. Fu, R. Tang, Y. Wang, Y.-H. Qi, L. Liu, Data-driven interior plan generation for residential buildings, ACM Transactions on Graphics 38 (6) (2019) 1–12. " + D + "10.1145/3355089.3356556",
 "hu2020": "R. Hu, Z. Huang, Y. Tang, O. van Kaick, H. Zhang, H. Huang, Graph2Plan: learning floorplan generation from layout graphs, ACM Transactions on Graphics 39 (4) (2020) 118. " + D + "10.1145/3386569.3392391",
 "shabani2023": "M.A. Shabani, S. Hosseini, Y. Furukawa, HouseDiffusion: vector floorplan generation via a diffusion model with discrete and continuous denoising, in: CVPR 2023, pp. 5466–5475. " + D + "10.1109/CVPR52729.2023.00529",
 "nauata2020": "N. Nauata, K.-H. Chang, C.-Y. Cheng, G. Mori, Y. Furukawa, House-GAN: relational generative adversarial networks for graph-constrained house layout generation, in: ECCV 2020, Springer, pp. 162–177. " + D + "10.1007/978-3-030-58452-8_10",
 "nauata2021": "N. Nauata, S. Hosseini, K.-H. Chang, H. Chu, C.-Y. Cheng, Y. Furukawa, House-GAN++: generative adversarial layout refinement network towards intelligent computational agent for professional architects, in: CVPR 2021, pp. 13632–13641. " + D + "10.1109/CVPR46437.2021.01342",
 "brilakis2020": "I. Brilakis, Structuring your research, lecture, Laing O'Rourke Centre for Construction Engineering and Technology, University of Cambridge, 2020. [AUTHOR: cite the lecture or omit]",
 "mitchell1976": "W.J. Mitchell, J.P. Steadman, R.S. Liggett, Synthesis and optimization of small rectangular floor plans, Environment and Planning B 3 (1) (1976) 37–70. " + D + "10.1068/b030037",
 "flemming1986": "U. Flemming, On the representation and generation of loosely packed arrangements of rectangles, Environment and Planning B 13 (2) (1986) 189–205. " + D + "10.1068/b130189",
 "flemming1989": "U. Flemming, More on the representation and generation of loosely packed arrangements of rectangles, Environment and Planning B 16 (3) (1989) 327–359. " + D + "10.1068/b160327",
 "roth1982": "J. Roth, R. Hashimshony, A. Wachman, Turning a graph into a rectangular floor plan, Building and Environment 17 (3) (1982) 163–173. " + D + "10.1016/0360-1323(82)90037-3",
 "kozminski1985": "K. Koźmiński, E. Kinnen, Rectangular duals of planar graphs, Networks 15 (2) (1985) 145–157. " + D + "10.1002/net.3230150202",
 "bhasker1988": "J. Bhasker, S. Sahni, A linear algorithm to find a rectangular dual of a planar triangulated graph, Algorithmica 3 (1988) 247–278. " + D + "10.1007/BF01762117",
 "kant1997": "G. Kant, X. He, Regular edge labeling of 4-connected plane graphs and its applications in graph drawing problems, Theoretical Computer Science 172 (1–2) (1997) 175–193. " + D + "10.1016/S0304-3975(95)00257-X",
 "shekhawat2021": "K. Shekhawat, N. Upasani, S. Bisht, R.N. Jain, A tool for computer-generated dimensioned floorplans based on given adjacencies, Automation in Construction 127 (2021) 103718. " + D + "10.1016/j.autcon.2021.103718",
 "bisht2022": "S. Bisht, K. Shekhawat, N. Upasani, R.N. Jain, R.J. Tiwaskar, C. Hebbar, Transforming an adjacency graph into dimensioned floorplan layouts, Computer Graphics Forum 41 (6) (2022) 5–22. " + D + "10.1111/cgf.14451",
 "michalek2002": "J. Michalek, R. Choudhary, P. Papalambros, Architectural layout design optimization, Engineering Optimization 34 (5) (2002) 461–484. " + D + "10.1080/03052150214016",
 "wu2018": "W. Wu, L. Fan, L. Liu, P. Wonka, MIQP-based layout design for building interiors, Computer Graphics Forum 37 (2) (2018) 511–521. " + D + "10.1111/cgf.13380",
 "rodrigues2013": "E. Rodrigues, A.R. Gaspar, Á. Gomes, An approach to the multi-level space allocation problem in architecture using a hybrid evolutionary technique, Automation in Construction 35 (2013) 482–498. " + D + "10.1016/j.autcon.2013.06.005",
 "dino2016": "I.G. Dino, An evolutionary approach for 3D architectural space layout design exploration, Automation in Construction 69 (2016) 131–150. " + D + "10.1016/j.autcon.2016.05.020",
 "laignel2021": "G. Laignel, N. Pozin, X. Geffrier, L. Delevaux, F. Brun, B. Dolla, Floor plan generation through a mixed constraint programming-genetic optimization approach, Automation in Construction 123 (2021) 103491. " + D + "10.1016/j.autcon.2020.103491",
 "merrell2010": "P. Merrell, E. Schkufza, V. Koltun, Computer-generated residential building layouts, ACM Transactions on Graphics 29 (6) (2010) 181." + U,
 "grasl2013": "T. Grasl, A. Economou, From topologies to shapes: parametric shape grammars implemented by graphs, Environment and Planning B 40 (5) (2013) 905–922. " + D + "10.1068/b38156",
 "muller2006": "P. Müller, P. Wonka, S. Haegler, A. Ulmer, L. Van Gool, Procedural modeling of buildings, ACM Transactions on Graphics 25 (3) (2006) 614–623. " + D + "10.1145/1141911.1141931",
 "marson2010": "F. Marson, S.R. Musse, Automatic real-time generation of floor plans based on squarified treemaps algorithm, International Journal of Computer Games Technology 2010 (2010) 624817. " + D + "10.1155/2010/624817",
 "bruls2000": "M. Bruls, K. Huizing, J.J. van Wijk, Squarified treemaps, in: Data Visualization 2000, Eurographics, pp. 33–42. " + D + "10.2312/VisSym/VisSym00/033-042",
 "knecht2010": "K. Knecht, R. König, Generating floor plan layouts with k-d trees and evolutionary algorithms, in: Generative Art 2010, pp. 238–253.",
 "lopes2010": "R. Lopes, T. Tutenel, R.M. Smelik, K.J. de Kraker, R. Bidarra, A constrained growth method for procedural floor plan generation, in: GAME-ON 2010, Leicester, 2010. [REF: page range unverified]",
 "che2026": "L. Che, S. Wen, S. Huang, C. Wang, Y. Yang, G. Dudek, X. Wang, J. Su, MANSION: multi-floor language-to-3D scene generation for long-horizon tasks, preprint, arXiv:2603.11554, 2026.",
 "koenig2014": "R. Koenig, K. Knecht, Comparing two evolutionary algorithm based methods for layout generation: dense packing versus subdivision, AI EDAM 28 (3) (2014) 285–299. " + D + "10.1017/S0890060414000237",
 "chang2021": "K.-H. Chang, C.-Y. Cheng, J. Luo, S. Murata, M. Nourbakhsh, Y. Tsuji, Building-GAN: graph-conditioned architectural volumetric design generation, in: ICCV 2021, pp. 11956–11965. " + D + "10.1109/ICCV48922.2021.01174",
 "liang2025": "J. Liang, X. Zhong, S. Zhao, P. Fricker, I. Koh, Building-graph-AI: graph neural networks learning and generating 3D detailed and layered building models, International Journal of Architectural Computing 23 (3) (2025) 640–654. " + D + "10.1177/14780771251352946",
 "kakooee2025": "R. Kakooee, B. Dillenburger, Illuminating spaces: deep reinforcement learning and laser-wall partitioning for architectural layout generation, preprint, arXiv:2502.04407, 2025.",
 "luo2025": "G. Luo, X. Zhou, L. Feng, J. Liu, P. Liu, Y. Liao, W. Shan, H. Qi, Controllable and flexible residential floor plan layout design based on multi-agent deep reinforcement learning with layout prior size and similar experience abandon, Advanced Engineering Informatics 68 (2025) 103702. " + D + "10.1016/j.aei.2025.103702",
 "fitkau2026": "I. Fitkau, T. Hartmann, Single-agent RL approach for path planning and floor plan design in dynamic environments, Advanced Engineering Informatics 74 (2026) 104461. " + D + "10.1016/j.aei.2026.104461",
 "changlin2027": "M.-H. Chang, Y.-C. Lin, C.-L. Liu, Hybrid constraint programming and deep reinforcement learning for automated retail facility layout planning, Advanced Engineering Informatics 77 (2027) 105201. " + D + "10.1016/j.aei.2026.105201",
 "lara2026": "L. Lara, A. Milios, Z.H. Luo, A. Sharma, G.Y. Luo, C. Beckham, F. Golemo, C. Pal, Generative floor plan design with LLMs via reinforcement learning with verifiable rewards, preprint, arXiv:2605.14117, 2026.",
 "jiang2026": "Z. Jiang, D. Zhang, Space syntax-guided post-training for residential floor plan generation, preprint, arXiv:2602.22507, 2026.",
 "wong1986": "D.F. Wong, C.L. Liu, A new algorithm for floorplan design, in: DAC 1986, pp. 101–107. " + D + "10.1145/318013.318030",
 "murata1996": "H. Murata, K. Fujiyoshi, S. Nakatake, Y. Kajitani, VLSI module placement based on rectangle-packing by the sequence-pair, IEEE Transactions on Computer-Aided Design of Integrated Circuits and Systems 15 (12) (1996) 1518–1524. " + D + "10.1109/43.552084",
 "changbstar2000": "Y.-C. Chang, Y.-W. Chang, G.-M. Wu, S.-W. Wu, B*-trees: a new representation for non-slicing floorplans, in: DAC 2000, pp. 458–463. " + D + "10.1145/337292.337541",
 "adya2003": "S.N. Adya, I.L. Markov, Fixed-outline floorplanning: enabling hierarchical design, IEEE Transactions on VLSI Systems 11 (6) (2003) 1120–1135. " + D + "10.1109/TVLSI.2003.817546",
 "young2001": "F.Y. Young, C.C.N. Chu, W.S. Luk, Y.C. Wong, Handling soft modules in general nonslicing floorplan using Lagrangian relaxation, IEEE Transactions on Computer-Aided Design of Integrated Circuits and Systems 20 (5) (2001) 687–692. " + D + "10.1109/43.920707",
 "cong2004": "J. Cong, J. Wei, Y. Zhang, A thermal-driven floorplanning algorithm for 3D ICs, in: ICCAD 2004, pp. 306–313. " + D + "10.1109/ICCAD.2004.1382591",
 "tang2000": "X. Tang, R. Tian, D.F. Wong, Fast evaluation of sequence pair in block placement by longest common subsequence computation, in: DATE 2000, pp. 106–111. " + D + "10.1109/DATE.2000.840024",
 "kirkpatrick1983": "S. Kirkpatrick, C.D. Gelatt, M.P. Vecchi, Optimization by simulated annealing, Science 220 (4598) (1983) 671–680. " + D + "10.1126/science.220.4598.671",
 "kozminski1991": "K. Koźmiński, Benchmarks for layout synthesis: evolution and current status, in: DAC 1991, pp. 265–270. " + D + "10.1145/127601.127678",
 "caldwell2002": "A.E. Caldwell, I.L. Markov, A.B. Kahng, Toward CAD-IP reuse: a web bookshelf of fundamental algorithms, IEEE Design & Test of Computers 19 (3) (2002) 70–79. " + D + "10.1109/MDT.2002.1003801",
 "weiler1986": "K.J. Weiler, Topological structures for geometric modeling, doctoral dissertation, Rensselaer Polytechnic Institute, 1986.",
 "masuda1993": "H. Masuda, Topological operators and Boolean operations for complex-based nonmanifold geometric models, Computer-Aided Design 25 (2) (1993) 119–129. " + D + "10.1016/0010-4485(93)90097-8",
 "aish2013": "R. Aish, A. Pratap, Spatial information modeling of buildings using non-manifold topology with ASM and DesignScript, in: Advances in Architectural Geometry 2012, Springer, 2013, pp. 25–36. " + D + "10.1007/978-3-7091-1251-9_1",
 "jabi2017": "W. Jabi, S. Soe, P. Theobald, R. Aish, S. Lannon, Enhancing parametric design through non-manifold topology, Design Studies 52 (2017) 96–114. " + D + "10.1016/j.destud.2017.04.003",
 "jabi2018": "W. Jabi, R. Aish, S. Lannon, A. Chatzivasileiadi, N.M. Wardhana, Topologic: a toolkit for spatial and topological modelling, in: eCAADe 36, vol. 2, 2018, pp. 449–458.",
 "jabi2025": "W. Jabi, TopologicPy: a syntopic integration of geometry, topology, and semantics in architectural design, in: Formal Methods in Architecture (FMA 2024), Springer, 2025, pp. 3–8. " + D + "10.1007/978-3-032-02782-5_1",
 "jabi2024sw": "W. Jabi, topologicpy, software, version 0.9.71, Zenodo, 2024. " + D + "10.5281/zenodo.11555172",
 "jabialymani2020": "W. Jabi, A. Alymani, Graph machine learning using 3D topological models, in: SimAUD 2020, p. 34.",
 "alymani2023": "A. Alymani, W. Jabi, P. Corcoran, Modelling the relationships between ground and buildings using 3D architectural topological models utilising graph machine learning, in: Formal Methods in Architecture (FMA 2022), Springer, 2023, pp. 287–305. " + D + "10.1007/978-981-99-2217-8_16",
 "becker2009": "T. Becker, C. Nagel, T.H. Kolbe, A multilayered space-event model for navigation in indoor spaces, in: 3D Geo-Information Sciences, Springer, 2009, pp. 61–77. " + D + "10.1007/978-3-540-87395-2_5",
 "ogc2014": "Open Geospatial Consortium, OGC IndoorGML, Version 1.0, OGC 14-005r3, 2014.",
 "iso16739": "International Organization for Standardization, ISO 16739-1:2024 Industry Foundation Classes (IFC) for data sharing in the construction and facility management industries, Part 1: Data schema, ISO, 2024.",
 "marcinkeviciute2023": "D. Marcinkeviciute, W. Jabi, Plausible layout generation using machine learning, evolutionary optimisation and parametric methods, in: Formal Methods in Architecture (FMA 2022), Springer, 2023, pp. 251–268. " + D + "10.1007/978-981-99-2217-8_14",
 "dounasjabi2025": "T. Dounas, W. Jabi, Towards bridging shape and graph grammars through topology, in: eCAADe 2025, vol. 1, pp. 663–672. " + D + "10.52842/conf.ecaade.2025.1.663",
 "allen1983": "J.F. Allen, Maintaining knowledge about temporal intervals, Communications of the ACM 26 (11) (1983) 832–843. " + D + "10.1145/182.358434",
 "balbiani1998": "P. Balbiani, J.-F. Condotta, L. Fariñas del Cerro, A model for reasoning about bidimensional temporal relations, in: KR'98: Principles of Knowledge Representation and Reasoning, Morgan Kaufmann, 1998, pp. 124–130.",
 "cordella2004": "L.P. Cordella, P. Foggia, C. Sansone, M. Vento, A (sub)graph isomorphism algorithm for matching large graphs, IEEE Transactions on Pattern Analysis and Machine Intelligence 26 (10) (2004) 1367–1372. " + D + "10.1109/TPAMI.2004.75",
 "hagberg2008": "A.A. Hagberg, D.A. Schult, P.J. Swart, Exploring network structure, dynamics, and function using NetworkX, in: SciPy 2008, pp. 11–15. " + D + "10.25080/TCWV9851",
 "gavrilov2020": "E. Gavrilov, S. Schneider, M. Dennemark, R. Koenig, Computer-aided approach to public buildings floor plan generation. Magnetizing Floor Plan Generator, Procedia Manufacturing 44 (2020) 132–139. " + D + "10.1016/j.promfg.2020.02.214",
 "perron2025": "L. Perron, F. Didier, CP-SAT, software, in: Google OR-Tools, version 9.15, Google, 2025. [AUTHOR: citation form as the OR-Tools documentation asks]",
 "demoura2008": "L. de Moura, N. Bjørner, Z3: an efficient SMT solver, in: TACAS 2008, LNCS 4963, Springer, pp. 337–340. " + D + "10.1007/978-3-540-78800-3_24",
 "schlichtkrull2018": "M. Schlichtkrull, T.N. Kipf, P. Bloem, R. van den Berg, I. Titov, M. Welling, Modeling relational data with graph convolutional networks, in: ESWC 2018, LNCS 10843, Springer, pp. 593–607. " + D + "10.1007/978-3-319-93417-4_38",
 "pedersen2000": "K. Pedersen, J. Emblemsvåg, R. Bailey, J.K. Allen, F. Mistree, Validating design methods and research: the validation square, in: ASME 2000 Design Engineering Technical Conferences, DETC2000/DTM-14579, pp. 379–390. " + D + "10.1115/DETC2000/DTM-14579",
 "sargent2013": "R.G. Sargent, Verification and validation of simulation models, Journal of Simulation 7 (1) (2013) 12–24. " + D + "10.1057/jos.2012.20",
 "barr2015": "E.T. Barr, M. Harman, P. McMinn, M. Shahbaz, S. Yoo, The oracle problem in software testing: a survey, IEEE Transactions on Software Engineering 41 (5) (2015) 507–525. " + D + "10.1109/TSE.2014.2372785",
 "jia2011": "Y. Jia, M. Harman, An analysis and survey of the development of mutation testing, IEEE Transactions on Software Engineering 37 (5) (2011) 649–678. " + D + "10.1109/TSE.2010.62",
 "chen2018": "T.Y. Chen, F.-C. Kuo, H. Liu, P.-L. Poon, D. Towey, T.H. Tse, Z.Q. Zhou, Metamorphic testing: a review of challenges and opportunities, ACM Computing Surveys 51 (1) (2018) 1–27. " + D + "10.1145/3143561",
 "mckeeman1998": "W.M. McKeeman, Differential testing for software, Digital Technical Journal 10 (1) (1998) 100–107.",
 "achlioptas2000": "D. Achlioptas, C. Gomes, H. Kautz, B. Selman, Generating satisfiable problem instances, in: AAAI-2000, AAAI Press, pp. 256–261.",
 "cheeseman1991": "P. Cheeseman, B. Kanefsky, W.M. Taylor, Where the really hard problems are, in: IJCAI-91, vol. 1, pp. 331–337.",
 "wilson1927": "E.B. Wilson, Probable inference, the law of succession, and statistical inference, Journal of the American Statistical Association 22 (158) (1927) 209–212." + U,
 "wilcoxon1945": "F. Wilcoxon, Individual comparisons by ranking methods, Biometrics Bulletin 1 (6) (1945) 80–83." + U,
 "bazjanac2010": "V. Bazjanac, Space boundary requirements for modeling of building geometry for energy and other performance simulation, in: CIB W78 2010: 27th International Conference, Cairo, paper w78-2010-127.",
 "hillier1984": "B. Hillier, J. Hanson, The Social Logic of Space, Cambridge University Press, 1984. " + D + "10.1017/CBO9780511597237",
 "gurcan2026": "C.G. Gurcan Bahadir, T. Tong, Computational approaches to space planning: a systematic review of enhancing architectural layouts, International Journal of Architectural Computing 24 (1) (2026) 141–180. " + D + "10.1177/14780771241310215",
 "liu2025": "J. Liu, Y. Xue, H. Ni, R. Yu, Z. Zhou, S.X. Huang, Computer-aided layout generation for building design: a review, Computational Visual Media 11 (4) (2025) 677–707. " + D + "10.26599/CVM.2025.9450484",
 "medjdoub2000": "B. Medjdoub, B. Yannou, Separating topology and geometry in space planning, Computer-Aided Design 32 (1) (2000) 39–61. " + D + "10.1016/S0010-4485(99)00084-6",
 "schwarz1994": "A. Schwarz, D.M. Berry, E. Shaviv, Representing and solving the automated building design problem, Computer-Aided Design 26 (9) (1994) 689–698. " + D + "10.1016/0010-4485(94)90019-1",
 "wang2018": "X.-Y. Wang, Y. Yang, K. Zhang, Customization and generation of floor plans based on graph transformations, Automation in Construction 94 (2018). " + D + "10.1016/j.autcon.2018.07.017 [REF: pages to add]",
 "baykan1997": "C.A. Baykan, M.S. Fox, Spatial synthesis by disjunctive constraint satisfaction, Artificial Intelligence for Engineering Design, Analysis and Manufacturing 11 (4) (1997) 245–262. " + D + "10.1017/S0890060400003206",
 "shi2020": "F. Shi, R.K. Soman, J. Han, J.K. Whyte, Addressing adjacency constraints in rectangular floor plans using Monte-Carlo Tree Search, Automation in Construction 115 (2020) 103187. " + D + "10.1016/j.autcon.2020.103187",
 "nisztuk2019": "M. Nisztuk, P.B. Myszkowski, Hybrid evolutionary algorithm applied to automated floor plan generation, International Journal of Architectural Computing 17 (3) (2019) 260–283. " + D + "10.1177/1478077119832982",
 "klawitter2021": "J. Klawitter, F. Klesen, A. Wolff, Algorithms for floor planning with proximity requirements, preprint, arXiv:2107.05036, 2021. [REF: check for a published version]",
 "arvin2002": "S.A. Arvin, D.H. House, Modeling architectural design objectives in physically based space planning, Automation in Construction 11 (2) (2002) 213–225. " + D + "10.1016/S0926-5805(00)00099-6",
 "guo2017": "Z. Guo, B. Li, Evolutionary approach for spatial architecture layout design enhanced by an agent-based topology finding system, Frontiers of Architectural Research 6 (1) (2017) 53–62. " + D + "10.1016/j.foar.2016.11.003",
 "bao2013": "F. Bao, D.-M. Yan, N.J. Mitra, P. Wonka, Generating and exploring good building layouts, ACM Transactions on Graphics 32 (4) (2013) 122. [REF: DOI to add]",
 "peng2014": "C.-H. Peng, Y.-L. Yang, P. Wonka, Computing layouts with deformable templates, ACM Transactions on Graphics 33 (4) (2014) 99. " + D + "10.1145/2601097.2601164",
 "klavins2004": "E. Klavins, R. Ghrist, D. Lipsky, Graph grammars for self assembling robotic systems, in: IEEE International Conference on Robotics and Automation (ICRA) 2004. " + D + "10.1109/ROBOT.2004.1302558 [REF: pages to add]",
 "rossi2018": "A. Rossi, O. Tessmann, From voxels to parts: hierarchical discrete modeling for design and assembly, in: ICGG 2018, Springer, 2019. " + D + "10.1007/978-3-319-95588-9_86 [REF: pages to add]",
 "merrell2011": "P. Merrell, D. Manocha, Model synthesis: a general procedural modeling algorithm, IEEE Transactions on Visualization and Computer Graphics (2011). " + D + "10.1109/TVCG.2010.112 [REF: volume and pages to add]",
 "tigas2021": "P. Tigas, T. Hosmer, Spatial assembly: generative architecture with reinforcement learning, self play and tree search, preprint, arXiv:2101.07579, 2021.",
 "para2021": "W. Para, P. Guerrero, T. Kelly, L.J. Guibas, P. Wonka, Generative layout modeling using constraint graphs, in: ICCV 2021, pp. 6690–6700. " + D + "10.1109/ICCV48922.2021.00662",
 "kakooee2024": "R. Kakooee, B. Dillenburger, Reimagining space layout design through deep reinforcement learning, Journal of Computational Design and Engineering 11 (3) (2024). [REF: pages and DOI to add]",
 "wortmann2019": "T. Wortmann, Genetic evolution vs. function approximation: benchmarking algorithms for architectural design optimization, Journal of Computational Design and Engineering 6 (3) (2019) 414–428. " + D + "10.1016/j.jcde.2018.09.001",
 "veloso2019": "P. Veloso, J. Rhee, R. Krishnamurti, Multi-agent space planning: a literature review (2008–2017), in: CAAD Futures 2019. [REF: proceedings details and pages to add]",
 "gan2022": "V.J.L. Gan, BIM-based graph data model for automatic generative design of modular buildings, Automation in Construction 134 (2022) 104062. " + D + "10.1016/j.autcon.2021.104062",
}

src, out = sys.argv[1], sys.argv[2]
text = open(src, encoding="utf8").read()
order: list[str] = []


def number(m: re.Match) -> str:
    nums = []
    for key in re.findall(r"@([A-Za-z0-9]+)", m.group(0)):
        if key not in REFS:
            raise SystemExit(f"unknown citation key: {key}")
        if key not in order:
            order.append(key)
        nums.append(order.index(key) + 1)
    return "[" + ", ".join(str(n) for n in sorted(nums)) + "]"


text = re.sub(r"\[@[A-Za-z0-9]+(?:; @[A-Za-z0-9]+)*\]", number, text)
refs = "\n\n".join(f"[{i + 1}] {REFS[k]}" for i, k in enumerate(order))
text = text.replace("{{REFERENCES}}", refs)
open(out, "w", encoding="utf8").write(text)
print(f"{len(order)} references cited; unused keys: {sorted(set(REFS) - set(order))}")
