module cfar_detect (
    input clk,
    input rst,
    input valid_in,
    input [15:0] cell_in,
    input [7:0] alpha_q4,
    input [15:0] min_thresh,
    output reg valid_out,
    output reg detect,
    output reg [15:0] cut_mag,
    output reg [15:0] threshold
);

    reg [15:0] sr [0:9];
    reg [3:0] count;
    integer k;

    wire [19:0] ref_sum;
    wire [15:0] avg;
    wire [27:0] product;
    wire [27:0] thr_raw;
    wire [15:0] thr;

    assign ref_sum = {4'd0, cell_in}
                   + {4'd0, sr[0]}
                   + {4'd0, sr[1]}
                   + {4'd0, sr[2]}
                   + {4'd0, sr[6]}
                   + {4'd0, sr[7]}
                   + {4'd0, sr[8]}
                   + {4'd0, sr[9]};

    assign avg     = ref_sum[18:3];
    assign product = avg * alpha_q4;
    assign thr_raw = product >> 4;

    assign thr = (thr_raw > 28'd65535) ? 16'hFFFF :
                 (thr_raw < {12'd0, min_thresh}) ? min_thresh :
                 thr_raw[15:0];

    always @(posedge clk) begin
        if (rst) begin
            for (k = 0; k < 10; k = k + 1)
                sr[k] <= 16'd0;

            count     <= 4'd0;
            valid_out <= 1'b0;
            detect    <= 1'b0;
            cut_mag   <= 16'd0;
            threshold <= 16'd0;
        end else if (!valid_in) begin
            valid_out <= 1'b0;
            detect    <= 1'b0;
        end else begin
            sr[0] <= cell_in;

            for (k = 1; k < 10; k = k + 1)
                sr[k] <= sr[k-1];

            if (count >= 4'd10) begin
                valid_out <= 1'b1;
                cut_mag   <= sr[4];
                threshold <= thr;
                detect    <= (sr[4] > thr);
            end else begin
                count     <= count + 4'd1;
                valid_out <= 1'b0;
                detect    <= 1'b0;
            end
        end
    end

endmodule
